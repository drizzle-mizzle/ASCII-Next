use numpy::{PyArray2, PyReadonlyArray2, ndarray::Array2};
use pyo3::{exceptions::PyValueError, prelude::*};

mod tone;

// NumPy 2 rounds the scalar contribution to f32 before adding it. NumPy 1
// adds in f64 and rounds on assignment. A one-bit change propagates downstream.
fn add_error(sample: &mut f32, delta: f64, wide_add: bool) {
    if wide_add {
        *sample = (f64::from(*sample) + delta) as f32;
    } else {
        *sample += delta as f32;
    }
}

#[pyfunction]
#[pyo3(signature = (tone, levels, strength, cancelled=None, *, wide_add=false))]
fn floyd_steinberg<'py>(
    py: Python<'py>,
    tone: PyReadonlyArray2<'py, f32>,
    levels: i32,
    strength: f64,
    cancelled: Option<Py<PyAny>>,
    wide_add: bool,
) -> PyResult<Option<Bound<'py, PyArray2<i32>>>> {
    if levels < 2 || !(0.0..=2.0).contains(&strength) {
        return Err(PyValueError::new_err("Invalid levels or dither strength"));
    }
    let maximum = f64::from(levels - 1);
    // Keep an owned copy while the interpreter is detached.
    let mut work = tone.as_array().to_owned();
    drop(tone);
    let indices = py.detach(move || -> PyResult<_> {
        let (rows, columns) = work.dim();
        let mut result = Array2::zeros((rows, columns));
        for y in 0..rows {
            if let Some(check) = &cancelled
                && Python::attach(|py| check.call0(py)?.is_truthy(py))?
            {
                return Ok(None);
            }
            let forward = y % 2 == 0;
            for step in 0..columns {
                let x = if forward { step } else { columns - 1 - step };
                let old = f64::from(work[[y, x]]);
                if old.is_nan() {
                    return Err(PyValueError::new_err("cannot convert float NaN to integer"));
                }
                let index = (old.clamp(0.0, 1.0) * maximum).round_ties_even();
                result[[y, x]] = index as i32;
                let error = (old - index / maximum) * strength;
                let left = x.checked_sub(1);
                let right = (x + 1 < columns).then_some(x + 1);
                let (next, behind) = if forward {
                    (right, left)
                } else {
                    (left, right)
                };

                if let Some(next) = next {
                    add_error(&mut work[[y, next]], error * (7.0 / 16.0), wide_add);
                }
                if y + 1 < rows {
                    if let Some(behind) = behind {
                        add_error(&mut work[[y + 1, behind]], error * (3.0 / 16.0), wide_add);
                    }
                    add_error(&mut work[[y + 1, x]], error * (5.0 / 16.0), wide_add);
                    if let Some(next) = next {
                        add_error(&mut work[[y + 1, next]], error * (1.0 / 16.0), wide_add);
                    }
                }
            }
        }
        Ok(Some(result))
    })?;
    Ok(indices.map(|array| PyArray2::from_owned_array(py, array)))
}

#[pymodule]
fn ascii_next_native(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_function(wrap_pyfunction!(floyd_steinberg, module)?)?;
    module.add_function(wrap_pyfunction!(tone::prepare_tone, module)?)
}
