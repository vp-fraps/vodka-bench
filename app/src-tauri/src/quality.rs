// SPDX-License-Identifier: GPL-3.0-or-later
//! vodka-bench: how far a run's pictures are from a reference run's ("écart d'image à la
//! référence"), from the shot stills both kept (`launch --keep-raw`: `<run>\data\stills\<shot>-<k>.jpg`,
//! or `<run>\stills\`). Every shot has a pinned camera and a held clock, so the same still of the
//! same shot shows the same view; what differs is the rendering (and the traffic and weather, which
//! Bench does not hold: noise).
//!
//! This is a distance, not a quality: a picture better than the reference (shadows the reference
//! lacked) is as far from it as a worse one (14/12/2026: far shadows every 3rd frame gave SSIM 0.65
//! on the house yard, with a better picture).
//!
//! Per still: SSIM on the luma (8x8 windows, step 4) and the mean absolute luma difference (0-255).
//! The full-size stills (`stills-full/`, `launch --full-stills`: the output resolution, JPEG 0.95
//! 4:4:4) are used when both runs have them, compared at up to 1920 wide; else the reduced stills
//! (1280x720 JPEG), compared at 960 wide.

use serde_json::{json, Value};
use std::path::{Path, PathBuf};

const MAX_W: u32 = 960;
/// vodka-bench: the full-size stills are compared at their own size (up to 1920 wide): the blur of
/// an upscaler shows at full size only.
const MAX_W_FULL: u32 = 1920;

/// vodka-bench: the run's full-size stills folder (`stills-full/`), if it holds any.
fn full_dir(run: &Path) -> Option<PathBuf> {
    [run.join("data").join(bench_win::stills::FULL_DIR), run.join(bench_win::stills::FULL_DIR)].into_iter().find(|d| d.is_dir())
}

/// The pair of files to compare for the still `name` (`<shot>-<k>.jpg`): the full-size ones when
/// both runs have them, else the reduced ones. (reference, run, full-size)
fn pair(name: &std::ffi::OsStr, ref_dirs: (&Path, Option<&Path>), run_dirs: (&Path, Option<&Path>)) -> (PathBuf, PathBuf, bool) {
    if let (Some(a), Some(b)) = (ref_dirs.1, run_dirs.1) {
        let (fa, fb) = (a.join(name), b.join(name));
        if fa.is_file() && fb.is_file() {
            return (fa, fb, true);
        }
    }
    (ref_dirs.0.join(name), run_dirs.0.join(name), false)
}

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
    let (rfull, ffull) = (full_dir(run), full_dir(reference));
    let mut files: Vec<PathBuf> = std::fs::read_dir(&fd).map_err(|e| e.to_string())?.flatten().map(|e| e.path()).filter(|p| is_still(p)).collect();
    files.sort();
    let mut per_shot: indexmap::IndexMap<String, Vec<Value>> = Default::default();
    let mut missing = vec![];
    let mut full_used = 0;
    for f in files {
        let Some((shot, k)) = shot_of(&f) else { continue };
        let (f, other, full) = pair(f.file_name().unwrap(), (&fd, ffull.as_deref()), (&rd, rfull.as_deref()));
        if !other.is_file() {
            missing.push(f.file_name().unwrap().to_string_lossy().into_owned());
            continue;
        }
        full_used += usize::from(full);
        let (ri, ci) = match (bench_win::imageio::decode(&f), bench_win::imageio::decode(&other)) {
            (Ok(a), Ok(b)) => (a, b),
            (Err(e), _) | (_, Err(e)) => {
                per_shot.entry(shot).or_default().push(json!({"still": k, "error": e}));
                continue;
            }
        };
        let tw = ri.w.min(if full { MAX_W_FULL } else { MAX_W }).max(16);
        let th = ((ri.h as u64 * tw as u64) / ri.w.max(1) as u64).max(16) as u32;
        let (a, b) = (luma_scaled(&ri, tw, th), luma_scaled(&ci, tw, th));
        let (s, m) = ssim_mad(&a, &b, tw as usize, th as usize);
        per_shot.entry(shot).or_default().push(json!({"still": k, "ssim": (s * 10000.0).round() / 10000.0, "mad": (m * 100.0).round() / 100.0,
            "size": [ci.w, ci.h], "reference_size": [ri.w, ri.h], "compared_width": tw, "source": if full { "stills-full" } else { "stills" }}));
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
        "ssim_mean": mean(&all_s), "mad_mean": mean(&all_m), "stills_compared": all_s.len(), "full_size_stills_compared": full_used,
        "missing_in_run": missing, "shots": shots,
        "measure": "ecart d'image a la reference (SSIM), pas une qualite",
        "note": "SSIM 1 = the same picture as the reference; lower = further from it, better or worse (shadows the reference lacks lower it too): a distance, not a quality. mad = mean absolute luma difference 0-255. Shots with traffic and the weather (not held) add noise: compare with a same-settings pass to know the floor. Judge by eye on the side-by-side sheet (--sheet)"
    }))
}

/// vodka-bench: a side-by-side sheet of `run` against `reference` (`--sheet`): one row per shot
/// (its first still, `<shot>-0`), the reference on the left, the run on the right, each at its own
/// size (the full-size stills when both runs have them), labelled. `shots`: those shots only (in
/// that order), else every shot the reference has. JPEG 0.95 4:4:4. Returns its record.
pub fn sheet(run: &Path, reference: &Path, out: &Path, shots: &[String], labels: (&str, &str)) -> Result<Value, String> {
    use bench_core::canvas::{Canvas, Fonts, Paint, Rgba};
    let rd = stills_dir(run).ok_or_else(|| format!("{}: no stills (run with --keep-raw)", run.display()))?;
    let fd = stills_dir(reference).ok_or_else(|| format!("{}: no stills (run with --keep-raw)", reference.display()))?;
    let (rfull, ffull) = (full_dir(run), full_dir(reference));
    let wanted: Vec<String> = if shots.is_empty() {
        let mut v: Vec<String> = std::fs::read_dir(&fd).map_err(|e| e.to_string())?.flatten().map(|e| e.path())
            .filter(|p| is_still(p)).filter_map(|p| shot_of(&p)).filter(|(_, k)| k == "0").map(|(s, _)| s).collect();
        v.sort();
        v
    } else {
        shots.to_vec()
    };
    let mut rows = vec![];
    for shot in &wanted {
        let name = std::ffi::OsString::from(format!("{shot}-0.jpg"));
        let (a, b, full) = pair(&name, (&fd, ffull.as_deref()), (&rd, rfull.as_deref()));
        if let (Ok(a), Ok(b)) = (bench_win::imageio::decode(&a), bench_win::imageio::decode(&b)) {
            rows.push((shot.clone(), full, a, b));
        }
    }
    if rows.is_empty() {
        return Err("no shot has a still in both runs".into());
    }
    const PAD: f32 = 16.0;
    const LABEL: f32 = 56.0;
    let cell_w = rows.iter().map(|r| r.2.w.max(r.3.w)).max().unwrap_or(1) as f32;
    let cell_h = |r: &(String, bool, bench_core::canvas::Rgb, bench_core::canvas::Rgb)| (cell_w * r.2.h as f32 / r.2.w.max(1) as f32).round();
    let w = PAD * 3.0 + cell_w * 2.0;
    let h = PAD + rows.iter().map(|r| LABEL + cell_h(r) + PAD).sum::<f32>();
    let fonts = Fonts::load();
    let mut c = Canvas::new(w as u32, h as u32, 1.0, Rgba::hex(0x0f1117));
    let mut y = PAD;
    let white = Paint::Solid(Rgba::hex(0xf3f5f9));
    for r in &rows {
        let ch = cell_h(r);
        let size = if r.1 { "" } else { " (captures réduites)" };
        for (i, (img, label)) in [(&r.2, labels.0), (&r.3, labels.1)].into_iter().enumerate() {
            let x = PAD + i as f32 * (cell_w + PAD);
            let text = format!("{}  ·  {label}{size}", r.0);
            let (sz, t) = c.fit(&fonts.bold, 34.0, 18.0, &text, 0.0, cell_w - 16.0);
            c.text(&fonts.bold, sz, x + 4.0, y + LABEL - 16.0, &t, white, 0.0);
            c.image_fit(img, x, y + LABEL, cell_w, ch);
        }
        y += LABEL + ch + PAD;
    }
    let img = c.to_rgb();
    let bgr: Vec<u8> = img.px.chunks_exact(3).flat_map(|p| [p[2], p[1], p[0]]).collect();
    if let Some(d) = out.parent() {
        let _ = std::fs::create_dir_all(d);
    }
    bench_win::video::write_jpeg_quality(out, &bgr, img.w, img.h, 3, bench_win::stills::FULL_JPEG_QUALITY).map_err(|e| format!("{}: {e}", out.display()))?;
    Ok(json!({"file": out.display().to_string(), "width": img.w, "height": img.h,
              "shots": rows.iter().map(|r| json!({"shot": r.0, "full_size": r.1})).collect::<Vec<_>>()}))
}

#[cfg(test)]
mod tests {
    use bench_core::canvas::Rgb;

    fn picture(w: u32, h: u32, seed: u32) -> Rgb {
        Rgb { w, h, px: (0..w * h * 3).map(|i| ((i / 3 % w) * 7 + (i / 3 / w) * 3 + seed) as u8).collect() }
    }

    #[test]
    fn full_size_stills_are_used_when_both_runs_have_them() {
        let root = std::env::temp_dir().join(format!("vodka-quality-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        for run in ["ref", "run"] {
            let d = root.join(run).join("data");
            std::fs::create_dir_all(d.join("stills")).unwrap();
            std::fs::create_dir_all(d.join("stills-full")).unwrap();
            for shot in ["house-yard-wide", "kitchen-dolly"] {
                bench_win::imageio::write_jpeg_file(&d.join("stills").join(format!("{shot}-0.jpg")), &picture(320, 180, 0)).unwrap();
            }
            // only the static shot has a full-size still; the run's differs a little
            bench_win::imageio::write_jpeg_file(&d.join("stills-full").join("house-yard-wide-0.jpg"), &picture(1280, 720, if run == "run" { 9 } else { 0 })).unwrap();
        }
        let q = super::compare(&root.join("run"), &root.join("ref")).unwrap();
        assert_eq!(q["full_size_stills_compared"], 1);
        let shot = |id: &str| q["shots"].as_array().unwrap().iter().find(|s| s["shot"] == id).unwrap()["stills"][0].clone();
        assert_eq!((shot("house-yard-wide")["source"].as_str(), shot("house-yard-wide")["compared_width"].as_u64()), (Some("stills-full"), Some(1280)));
        assert_eq!((shot("kitchen-dolly")["source"].as_str(), shot("kitchen-dolly")["compared_width"].as_u64()), (Some("stills"), Some(320)));
        assert!(q["measure"].as_str().unwrap().contains("pas une qualite"));
        // the side-by-side sheet: one row per shot asked, the full-size pair at its own size
        let out = root.join("sheet.jpg");
        let s = super::sheet(&root.join("run"), &root.join("ref"), &out, &["house-yard-wide".to_string()], ("base", "essai")).unwrap();
        assert_eq!(s["shots"][0]["full_size"], true);
        let img = bench_win::imageio::decode(&out).unwrap();
        assert_eq!(img.w, 16 * 3 + 1280 * 2);
        let _ = std::fs::remove_dir_all(&root);
    }
}
