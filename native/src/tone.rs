use numpy::{PyArray2, PyArrayMethods, PyReadonlyArray2, PyReadonlyArray3, ndarray::Array2};
use pyo3::{exceptions::PyValueError, prelude::*};

#[derive(FromPyObject)]
pub(crate) struct ToneSettings {
    smoothing: f32,
    local_contrast: f32,
    sharpness: f32,
    autocontrast: bool,
    cutoff: f64,
    contrast: f64,
    brightness: f64,
    gamma: f64,
    posterize_levels: u8,
    invert: bool,
}

fn luminance(rgb: PyReadonlyArray3<u8>, lut: PyReadonlyArray3<f32>) -> PyResult<Array2<f32>> {
    let pixels = rgb.as_array();
    let (rows, cols, channels) = pixels.dim();
    let weights = lut.as_array();
    if rows == 0 || cols == 0 || channels != 3 || weights.dim() != (256, 1, 3) {
        return Err(PyValueError::new_err(
            "Expected RGB pixels and a 256x1x3 table",
        ));
    }
    let table = weights
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("Non-contiguous table"))?;
    let pixels = pixels
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("Non-contiguous RGB"))?;
    let values = pixels.as_chunks::<3>().0.iter().map(|p| {
        let r = table[usize::from(p[0]) * 3];
        let g = table[usize::from(p[1]) * 3 + 1];
        let b = table[usize::from(p[2]) * 3 + 2];
        (r + g + b).clamp(0.0, 1.0)
    });
    Array2::from_shape_vec((rows, cols), values.collect())
        .map_err(|e| PyValueError::new_err(e.to_string()))
}

fn filter(py: Python<'_>, tone: &Bound<'_, PyArray2<f32>>, s: &ToneSettings) -> PyResult<()> {
    let cv = py.import("cv2")?;
    if s.smoothing > 0.0 {
        let smooth = cv.call_method1("bilateralFilter", (tone, 5, 0.12, 1.0))?;
        let smooth = smooth.extract::<PyReadonlyArray2<f32>>()?;
        for (v, &other) in tone
            .try_readwrite()?
            .as_slice_mut()?
            .iter_mut()
            .zip(smooth.as_slice()?)
        {
            *v += (other - *v) * s.smoothing;
        }
    }
    if s.local_contrast > 0.0 {
        let bytes = tone
            .try_readonly()?
            .as_array()
            .mapv(|v| (v.clamp(0.0, 1.0) * 255.0).round_ties_even() as u8);
        let clahe = cv.call_method1("createCLAHE", (2.0, (8, 8)))?;
        let local = clahe.call_method1("apply", (PyArray2::from_owned_array(py, bytes),))?;
        let local = local.extract::<PyReadonlyArray2<u8>>()?;
        for (v, &byte) in tone
            .try_readwrite()?
            .as_slice_mut()?
            .iter_mut()
            .zip(local.as_slice()?)
        {
            *v += (f32::from(byte) / 255.0 - *v) * s.local_contrast;
        }
    }
    if s.sharpness > 0.0 {
        let blurred = cv.call_method1("GaussianBlur", (tone, (0, 0), 0.8))?;
        let blurred = blurred.extract::<PyReadonlyArray2<f32>>()?;
        for (v, &blur) in tone
            .try_readwrite()?
            .as_slice_mut()?
            .iter_mut()
            .zip(blurred.as_slice()?)
        {
            *v = (*v + s.sharpness * (*v - blur)).clamp(0.0, 1.0);
        }
    }
    Ok(())
}

// Match NumPy's linear percentile: subtract adjacent samples in f32, then
// interpolate in f64 from the nearer endpoint.
fn percentile(values: &mut [f32], percent: f64) -> f64 {
    let position = (values.len() - 1) as f64 * (percent / 100.0);
    let index = position.floor() as usize;
    let fraction = position - index as f64;
    if fraction == 0.0 {
        return f64::from(*values.select_nth_unstable_by(index, f32::total_cmp).1);
    }
    // Scan only the short tail for the adjacent value (cutoff is at most 20%).
    let (a, b) = if percent < 50.0 {
        let (left, &mut b, _) = values.select_nth_unstable_by(index + 1, f32::total_cmp);
        (left.iter().copied().reduce(f32::max).unwrap_or(b), b)
    } else {
        let (_, &mut a, right) = values.select_nth_unstable_by(index, f32::total_cmp);
        (a, right.iter().copied().reduce(f32::min).unwrap_or(a))
    };
    let difference = f64::from(b - a);
    if fraction < 0.5 {
        f64::from(a) + difference * fraction
    } else {
        f64::from(b) - difference * (1.0 - fraction)
    }
}

#[pyfunction]
pub(crate) fn prepare_tone<'py>(
    py: Python<'py>,
    rgb: PyReadonlyArray3<'py, u8>,
    lut: PyReadonlyArray3<'py, f32>,
    settings: ToneSettings,
    wide_autocontrast: bool,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let s = settings;
    if !(0.0..=20.0).contains(&s.cutoff) || s.posterize_levels == 1 {
        return Err(PyValueError::new_err("Invalid cutoff or posterization"));
    }
    let tone = PyArray2::from_owned_array(py, luminance(rgb, lut)?);
    // Rust powf and NumPy's vectorized power can differ by one ULP.
    let power = py.import("numpy")?.getattr("power")?;
    power.call1((&tone, 1.0 / 2.2, &tone))?;
    if s.smoothing > 0.0 || s.local_contrast > 0.0 || s.sharpness > 0.0 {
        filter(py, &tone, &s)?;
    }
    let mut limits = None;
    if s.autocontrast {
        let mut values = tone.try_readonly()?.as_slice()?.to_vec();
        let (low, high) = py.detach(|| {
            let low = percentile(&mut values, s.cutoff);
            let high = percentile(&mut values, 100.0 - s.cutoff);
            (low, high)
        });
        if high - low > 1e-6 {
            limits = Some((low, high - low));
        }
    }

    // The percentile scalars promote the entire remaining pipeline on NumPy 2.
    if wide_autocontrast && let Some((low, range)) = limits {
        let adjusted = tone.try_readonly()?.as_array().mapv(|v| {
            let scaled = ((f64::from(v) - low) / range).clamp(0.0, 1.0);
            ((scaled - 0.5) * s.contrast + 0.5 + s.brightness).clamp(0.0, 1.0)
        });
        let wide = PyArray2::from_owned_array(py, adjusted);
        power.call1((&wide, s.gamma, &wide))?;
        let levels = f64::from(s.posterize_levels) - 1.0;
        let source = wide.try_readonly()?;
        for (out, &v) in tone
            .try_readwrite()?
            .as_slice_mut()?
            .iter_mut()
            .zip(source.as_slice()?)
        {
            let v = if levels > 0.0 {
                (v * levels).round_ties_even() / levels
            } else {
                v
            };
            *out = if s.invert { (1.0 - v) as f32 } else { v as f32 };
        }
    } else {
        for v in tone.try_readwrite()?.as_slice_mut()? {
            if let Some((low, range)) = limits {
                *v = ((*v - low as f32) / range as f32).clamp(0.0, 1.0);
            }
            *v = ((*v - 0.5) * s.contrast as f32 + 0.5 + s.brightness as f32).clamp(0.0, 1.0);
        }
        power.call1((&tone, s.gamma, &tone))?;
        if s.posterize_levels > 0 || s.invert {
            let levels = f32::from(s.posterize_levels) - 1.0;
            for v in tone.try_readwrite()?.as_slice_mut()? {
                if levels > 0.0 {
                    *v = (*v * levels).round_ties_even() / levels;
                }
                if s.invert {
                    *v = 1.0 - *v;
                }
            }
        }
    }
    Ok(tone)
}
