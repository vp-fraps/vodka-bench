// SPDX-License-Identifier: GPL-3.0-or-later
//! vodka-bench: picture quality of a run against a reference run, from the shot stills both kept
//! (`launch --keep-raw`: `<run>\data\stills\<shot>-<k>.jpg`, or `<run>\stills\`). Every shot has a
//! pinned camera and a held clock, so the same still of the same shot shows the same view; what
//! differs is the rendering (and the traffic and weather, which Bench does not hold: noise).
//!
//! Per still: SSIM on the luma (8x8 windows, step 4, after both pictures are scaled to the
//! reference's size, at most 960 wide) and the mean absolute luma difference (0-255).

use serde_json::{json, Value};
use std::path::{Path, PathBuf};

const MAX_W: u32 = 960;

fn stills_dir(run: &Path) -> Option<PathBuf> {
    [run.join("data").join("stills"), run.join("stills"), run.to_path_buf()].into_iter().find(|d| {
        d.is_dir() && std::fs::read_dir(d).map(|r| r.flatten().any(|e| is_still(&e.path()))).unwrap_or(false)
    })
}

fn is_still(p: &Path) -> bool {
    let n = p.file_name().map(|n| n.to_string_lossy().to_lowercase()).unwrap_or_default();
    (n.ends_with(".jpg") || n.ends_with(".png")) && n.contains('-') && !n.contains("mosaic") && !n.starts_with("evidence")
}

/// `<shot>-<k>.jpg` -> (shot, k)
fn shot_of(p: &Path) -> Option<(String, String)> {
    let stem = p.file_stem()?.to_string_lossy().into_owned();
    let (shot, k) = stem.rsplit_once('-')?;
    k.chars().all(|c| c.is_ascii_digit()).then(|| (shot.to_string(), k.to_string()))
}

/// Luma of an RGB picture scaled (box filter) to `tw` x `th`.
fn luma_scaled(img: &bench_core::canvas::Rgb, tw: u32, th: u32) -> Vec<f32> {
    let (w, h) = (img.w as usize, img.h as usize);
    let (tw, th) = (tw as usize, th as usize);
    let mut out = vec![0f32; tw * th];
    for ty in 0..th {
        let y0 = ty * h / th;
        let y1 = ((ty + 1) * h / th).max(y0 + 1).min(h);
        for tx in 0..tw {
            let x0 = tx * w / tw;
            let x1 = ((tx + 1) * w / tw).max(x0 + 1).min(w);
            let mut s = 0f32;
            for y in y0..y1 {
                let row = &img.px[(y * w) * 3..(y * w + w) * 3];
                for x in x0..x1 {
                    let p = &row[x * 3..x * 3 + 3];
                    s += 0.299 * p[0] as f32 + 0.587 * p[1] as f32 + 0.114 * p[2] as f32;
                }
            }
            out[ty * tw + tx] = s / ((y1 - y0) * (x1 - x0)) as f32;
        }
    }
    out
}

/// (SSIM, mean absolute difference) of two luma pictures of the same size.
pub fn ssim_mad(a: &[f32], b: &[f32], w: usize, h: usize) -> (f64, f64) {
    let (c1, c2) = ((0.01f64 * 255.0).powi(2), (0.03f64 * 255.0).powi(2));
    let (win, step) = (8usize, 4usize);
    let (mut sum, mut n) = (0f64, 0u64);
    let mut y = 0;
    while y + win <= h {
        let mut x = 0;
        while x + win <= w {
            let (mut sa, mut sb, mut saa, mut sbb, mut sab) = (0f64, 0f64, 0f64, 0f64, 0f64);
            for yy in y..y + win {
                for xx in x..x + win {
                    let (p, q) = (a[yy * w + xx] as f64, b[yy * w + xx] as f64);
                    sa += p;
                    sb += q;
                    saa += p * p;
                    sbb += q * q;
                    sab += p * q;
                }
            }
            let k = (win * win) as f64;
            let (ma, mb) = (sa / k, sb / k);
            let (va, vb, cov) = (saa / k - ma * ma, sbb / k - mb * mb, sab / k - ma * mb);
            sum += ((2.0 * ma * mb + c1) * (2.0 * cov + c2)) / ((ma * ma + mb * mb + c1) * (va + vb + c2));
            n += 1;
            x += step;
        }
        y += step;
    }
    let mad = a.iter().zip(b).map(|(p, q)| (p - q).abs() as f64).sum::<f64>() / a.len().max(1) as f64;
    (if n > 0 { sum / n as f64 } else { 0.0 }, mad)
}

/// The comparison record (JSON) of `run` against `reference`.
pub fn compare(run: &Path, reference: &Path) -> Result<Value, String> {
    let rd = stills_dir(run).ok_or_else(|| format!("{}: no stills (run with --keep-raw)", run.display()))?;
    let fd = stills_dir(reference).ok_or_else(|| format!("{}: no stills (run with --keep-raw)", reference.display()))?;
    let mut files: Vec<PathBuf> = std::fs::read_dir(&fd).map_err(|e| e.to_string())?.flatten().map(|e| e.path()).filter(|p| is_still(p)).collect();
    files.sort();
    let mut per_shot: indexmap::IndexMap<String, Vec<Value>> = Default::default();
    let mut missing = vec![];
    for f in files {
        let Some((shot, k)) = shot_of(&f) else { continue };
        let other = rd.join(f.file_name().unwrap());
        if !other.is_file() {
            missing.push(f.file_name().unwrap().to_string_lossy().into_owned());
            continue;
        }
        let (ri, ci) = match (bench_win::imageio::decode(&f), bench_win::imageio::decode(&other)) {
            (Ok(a), Ok(b)) => (a, b),
            (Err(e), _) | (_, Err(e)) => {
                per_shot.entry(shot).or_default().push(json!({"still": k, "error": e}));
                continue;
            }
        };
        let tw = ri.w.min(MAX_W).max(16);
        let th = ((ri.h as u64 * tw as u64) / ri.w.max(1) as u64).max(16) as u32;
        let (a, b) = (luma_scaled(&ri, tw, th), luma_scaled(&ci, tw, th));
        let (s, m) = ssim_mad(&a, &b, tw as usize, th as usize);
        per_shot.entry(shot).or_default().push(json!({"still": k, "ssim": (s * 10000.0).round() / 10000.0, "mad": (m * 100.0).round() / 100.0,
            "size": [ci.w, ci.h], "reference_size": [ri.w, ri.h]}));
    }
    let mut shots = vec![];
    let (mut all_s, mut all_m) = (vec![], vec![]);
    for (shot, v) in per_shot {
        let s: Vec<f64> = v.iter().filter_map(|x| x["ssim"].as_f64()).collect();
        let m: Vec<f64> = v.iter().filter_map(|x| x["mad"].as_f64()).collect();
        let mean = |x: &[f64]| if x.is_empty() { Value::Null } else { json!((x.iter().sum::<f64>() / x.len() as f64 * 10000.0).round() / 10000.0) };
        all_s.extend(s.iter().copied());
        all_m.extend(m.iter().copied());
        shots.push(json!({"shot": shot, "ssim": mean(&s), "mad": mean(&m), "stills": v}));
    }
    let mean = |x: &[f64]| if x.is_empty() { Value::Null } else { json!((x.iter().sum::<f64>() / x.len() as f64 * 10000.0).round() / 10000.0) };
    Ok(json!({
        "run": run.display().to_string(), "reference": reference.display().to_string(),
        "ssim_mean": mean(&all_s), "mad_mean": mean(&all_m), "stills_compared": all_s.len(),
        "missing_in_run": missing, "shots": shots,
        "note": "SSIM 1 = same picture; mad = mean absolute luma difference 0-255. Shots with traffic and the weather (not held) add noise: compare with a same-settings pass to know the floor"
    }))
}
