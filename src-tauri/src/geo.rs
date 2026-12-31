use geographiclib_rs::{DirectGeodesic, Geodesic, InverseGeodesic, PolygonArea, Winding};
use serde::Serialize;
use std::collections::HashMap;
type Coord = [f64; 2];
fn check(points: &[Coord]) -> Result<(), String> {
    if points.len() > 100_000
        || points
            .iter()
            .any(|[x, y]| !x.is_finite() || !y.is_finite() || x.abs() > 180. || y.abs() > 90.)
    {
        Err("Проверьте количество точек и координаты".into())
    } else {
        Ok(())
    }
}
#[derive(Serialize)]
pub struct Report {
    length: f64,
    area: f64,
    legs: Vec<Coord>,
    samples: Vec<Coord>,
}
#[tauri::command]
pub fn survey(
    mut points: Vec<Coord>,
    closed: bool,
    polygon: bool,
    step: Option<f64>,
) -> Result<Report, String> {
    check(&points)?;
    if points.len() < 2 {
        return Err("Нужны две вершины".into());
    }
    if (closed || polygon) && points.first() == points.last() {
        points.pop();
    }
    if (closed || polygon) && points.len() < 3 {
        return Err("Нужны три вершины".into());
    }
    let g = Geodesic::wgs84();
    let area = if polygon {
        let mut p = PolygonArea::new(&g, Winding::CounterClockwise);
        for [x, y] in &points {
            p.add_point(*y, *x)
        }
        p.compute(true).1.abs()
    } else {
        0.
    };
    if closed || polygon {
        points.push(points[0]);
    }
    let mut r = Report {
        length: 0.,
        area,
        legs: vec![],
        samples: vec![],
    };
    let mut next = 0.;
    if step.is_some_and(|s| !s.is_finite() || s <= 0.) {
        return Err("Шаг должен быть положительным".into());
    }
    for pair in points.windows(2) {
        let [x, y] = pair[0];
        let [u, v] = pair[1];
        let (d, az, _, _): (f64, f64, f64, f64) = g.inverse(y, x, v, u);
        if d < 1e-8 {
            continue;
        }
        r.legs.push([d, az.rem_euclid(360.)]);
        if let Some(delta) = step {
            while next < r.length + d - 1e-7 {
                if r.samples.len() >= 100_000 {
                    return Err("Увеличьте шаг".into());
                }
                let (lat, lon, _): (f64, f64, f64) = g.direct(y, x, az, next - r.length);
                r.samples.push([lon, lat]);
                next += delta;
            }
        }
        r.length += d;
    }
    if step.is_some() && !closed && !polygon && (next - r.length).abs() < 1e-7 {
        r.samples.push(*points.last().unwrap())
    }
    Ok(r)
}

// Bucket by Earth-centred coordinates to keep nearby points together across the date line.
#[tauri::command]
pub async fn nearby(points: Vec<Coord>, distance: f64) -> Result<Vec<(usize, usize, f64)>, String> {
    check(&points)?;
    if !(0.0..=100000.).contains(&distance) {
        return Err("Допустимый радиус 0–100 000 м".into());
    }
    let g = Geodesic::wgs84();
    let mut cells: HashMap<(i64, i64, i64), Vec<usize>> = HashMap::new();
    let mut out = vec![];
    let radius = 6_300_000.0 / distance.max(0.001);
    for (i, [lon, lat]) in points.iter().copied().enumerate() {
        let (s, c) = lat.to_radians().sin_cos();
        let (a, b) = lon.to_radians().sin_cos();
        let [x, y, z] = [b * c, a * c, s].map(|v| (radius * v).floor() as i64);
        for u in x - 1..=x + 1 {
            for v in y - 1..=y + 1 {
                for w in z - 1..=z + 1 {
                    if let Some(indices) = cells.get(&(u, v, w)) {
                        for &j in indices {
                            let d: f64 = g.inverse(lat, lon, points[j][1], points[j][0]);
                            if d <= distance {
                                out.push((j, i, d));
                                if out.len() >= 1000 {
                                    return Ok(out);
                                }
                            }
                        }
                    }
                }
            }
        }
        cells.entry((x, y, z)).or_default().push(i);
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn perimeter() {
        let p = vec![[0., 0.], [1., 0.], [1., 1.], [0., 1.], [0., 0.]];
        let r = survey(p, true, true, Some(100000.)).unwrap();
        assert!((r.length - 443770.9172483).abs() < 0.001);
        assert!((r.area - 12308778361.469).abs() < 0.01);
        assert_eq!(r.legs.len(), 4);
        assert_eq!(r.samples.len(), 5);
        assert_eq!(r.legs[0][1], 90.);
    }
    #[test]
    fn wrap() {
        let r = tauri::async_runtime::block_on(nearby(
            vec![[179.99999, 0.], [-179.99999, 0.], [0., 0.]],
            3.,
        ))
        .unwrap();
        assert_eq!(r.len(), 1);
    }
}
