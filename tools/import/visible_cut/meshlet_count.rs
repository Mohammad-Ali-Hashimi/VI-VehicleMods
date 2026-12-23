#![allow(dead_code)]
const MESHLET_LIMIT: usize = 128;

/// Vertices the GPU keeps to share between a meshlet's triangles: once a triangle's own are placed, it
/// may name only the last 32 of the list. Measured on 4,244 meshlets of four stock vehicle models: none
/// reaches further back than 31, and where a triangle needs an older vertex the list holds it once more.
/// A model whose triangles reach further back hangs the GPU on the console.
const REUSE: usize = 32;

/// A meshlet: its vertices in the order its triangles place them, one twice where it is needed again
/// after [`REUSE`] others, and its triangles as indices into that list.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
struct Meshlet {
    vertices: Vec<u32>,
    triangles: Vec<[u8; 3]>,
}

impl Meshlet {
    /// Where each corner of `t` lies in the list if it is the next triangle, `None` for a vertex it
    /// has to place (again).
    fn reach(&self, t: &[u32; 3]) -> [Option<usize>; 3] {
        let from = self.vertices.len().saturating_sub(REUSE);
        let mut at = t.map(|v| {
            (self.vertices[from..].iter().rposition(|x| *x == v)).map(|k| from + k)
        });
        // Each vertex placed may push another out of reach.
        loop {
            let first = (self.vertices.len() + Self::placed(t, &at)).saturating_sub(REUSE);
            if at.iter().flatten().all(|k| *k >= first) {
                return at;
            }
            at = at.map(|k| k.filter(|k| *k >= first));
        }
    }

    /// How many vertices `t` places, its corners lying where `at` says.
    fn placed(t: &[u32; 3], at: &[Option<usize>; 3]) -> usize {
        (0..3).filter(|&c| at[c].is_none() && !t[..c].contains(&t[c])).count()
    }

    /// Takes `t`, or leaves the meshlet as it was where it would pass [`MESHLET_LIMIT`].
    fn take(&mut self, t: &[u32; 3]) -> bool {
        let at = self.reach(t);
        if self.triangles.len() == MESHLET_LIMIT
            || self.vertices.len() + Self::placed(t, &at) > MESHLET_LIMIT
        {
            return false;
        }
        let before = self.vertices.len();
        let mut local = [0u8; 3];
        for c in 0..3 {
            let k = at[c].unwrap_or_else(|| {
                let new = self.vertices[before..].iter().position(|x| *x == t[c]);
                new.map_or_else(
                    || {
                        self.vertices.push(t[c]);
                        self.vertices.len() - 1
                    },
                    |k| before + k,
                )
            });
            local[c] = k as u8;
        }
        self.triangles.push(local);
        true
    }

    /// The meshlet of as many of `triangles` as fit, in their order, and how many that is.
    fn of(triangles: &[[u32; 3]]) -> (Self, usize) {
        let mut meshlet = Self::default();
        let taken = triangles.iter().take_while(|t| meshlet.take(t)).count();
        (meshlet, taken)
    }

    /// As many of `triangles` as fit, each next one the one that places the fewest vertices, of
    /// those the one that uses the vertex soonest out of reach; and which it holds.
    fn ordered(triangles: &[[u32; 3]]) -> (Self, Vec<bool>) {
        let mut meshlet = Self::default();
        let mut held = vec![false; triangles.len()];
        for _ in 0..triangles.len() {
            let next = (0..triangles.len()).filter(|&i| !held[i]).min_by_key(|&i| {
                let at = meshlet.reach(&triangles[i]);
                let oldest = at.iter().flatten().min().copied().unwrap_or(usize::MAX);
                (Self::placed(&triangles[i], &at), oldest)
            });
            match next {
                Some(i) if meshlet.take(&triangles[i]) => held[i] = true,
                _ => break,
            }
        }
        (meshlet, held)
    }
}

/// `triangles` cut into meshlets of at most 128 vertices and 128 triangles, near their order: each is
/// made of the next triangles that name at most 128 vertices, in their order where the meshlet holds
/// them all so with each vertex once, else ordered so that few are placed twice ([`REUSE`]).
fn meshlets(triangles: &[[u32; 3]]) -> Vec<Meshlet> {
    let mut out = Vec::new();
    let mut rest: std::collections::VecDeque<[u32; 3]> = triangles.iter().copied().collect();
    while !rest.is_empty() {
        let mut names = std::collections::HashSet::new();
        let mut group: Vec<[u32; 3]> = Vec::new();
        while let Some(t) = rest.front().filter(|_| group.len() < MESHLET_LIMIT) {
            let new = (0..3).filter(|&c| !names.contains(&t[c]) && !t[..c].contains(&t[c]));
            if names.len() + new.count() > MESHLET_LIMIT {
                break;
            }
            names.extend(*t);
            group.extend(rest.pop_front());
        }
        let (as_given, taken) = Meshlet::of(&group);
        if taken == group.len() && as_given.vertices.len() == names.len() {
            out.push(as_given);
            continue;
        }
        let (ordered, held) = Meshlet::ordered(&group);
        for (t, _) in group.iter().zip(&held).rev().filter(|(_, held)| !**held) {
            rest.push_front(*t);
        }
        out.push(ordered);
    }
    out
}

fn octahedral_pair(n: [f32; 3]) -> [f32; 2] {
    let sum = n[0].abs() + n[1].abs() + n[2].abs();
    if sum == 0.0 {
        return [0.0, 0.0];
    }
    let p = n.map(|x| x / sum);
    match p[2] < 0.0 {
        true => [
            (1.0 - p[1].abs()) * 1f32.copysign(p[0]),
            (1.0 - p[0].abs()) * 1f32.copysign(p[1]),
        ],
        false => [p[0], p[1]],
    }
}
const CONE_FLOOR: f64 = 0.166;
fn meshlet_cone(triangles: &[[u8; 3]], points: &[[f64; 3]]) -> u32 {
    let dot = |a: [f64; 3], b: [f64; 3]| a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    let unit = |v: [f64; 3]| {
        let length = dot(v, v).sqrt();
        (length > 1e-12).then(|| v.map(|x| x / length))
    };
    let normals: Vec<[f64; 3]> = (triangles.iter())
        .filter_map(|t| {
            let [a, b, c] = t.map(|i| points[usize::from(i)]);
            let e: [f64; 3] = std::array::from_fn(|i| b[i] - a[i]);
            let f: [f64; 3] = std::array::from_fn(|i| c[i] - a[i]);
            unit(std::array::from_fn(|i| {
                e[(i + 1) % 3] * f[(i + 2) % 3] - e[(i + 2) % 3] * f[(i + 1) % 3]
            }))
        })
        .collect();
    // The centre of a sphere about the normals, grown from their widest pair along an axis.
    let distance = |a: [f64; 3], b: [f64; 3]| {
        let d: [f64; 3] = std::array::from_fn(|i| a[i] - b[i]);
        dot(d, d).sqrt()
    };
    let widest = (0..3)
        .filter_map(|a| {
            let low = normals.iter().min_by(|m, n| m[a].total_cmp(&n[a]))?;
            let high = normals.iter().max_by(|m, n| m[a].total_cmp(&n[a]))?;
            Some((*low, *high))
        })
        .max_by(|m, n| distance(m.0, m.1).total_cmp(&distance(n.0, n.1)));
    let Some((low, high)) = widest else {
        return 0;
    };
    let mut centre: [f64; 3] = std::array::from_fn(|i| (low[i] + high[i]) / 2.0);
    let mut radius = distance(low, high) / 2.0;
    for n in &normals {
        let d = distance(*n, centre);
        if d > radius {
            let k = 0.5 + radius / d / 2.0;
            centre = std::array::from_fn(|i| centre[i] * k + n[i] * (1.0 - k));
            radius = (radius + d) / 2.0;
        }
    }
    let Some(axis) = unit(centre) else {
        return 0;
    };
    let pair = octahedral_pair(axis.map(|x| x as f32));
    let [x, y] = pair.map(|p| (31.0 + 31.0 * f64::from(p)).round().clamp(0.0, 62.0));
    // The axis as it is stored, so that its rounding widens the cone.
    let [u, v] = [x, y].map(|q| (q - 31.0) / 31.0);
    let up = 1.0 - u.abs() - v.abs();
    let stored = match up < 0.0 {
        true => [
            (1.0 - v.abs()) * 1f64.copysign(u),
            (1.0 - u.abs()) * 1f64.copysign(v),
            up,
        ],
        false => [u, v, up],
    };
    let Some(stored) = unit(stored) else {
        return 0;
    };
    let least = normals.iter().map(|n| dot(*n, stored)).fold(1.0, f64::min);
    let sine = (127.0 * (1.0 - least * least).max(0.0).sqrt()).ceil() as u32 + 1;
    if least <= CONE_FLOOR || sine > 127 {
        return 0;
    }
    (x as u32) << 14 | (y as u32) << 20 | (31 - (sine >> 2)) << 26
}
fn main(){ let a:Vec<String>=std::env::args().collect(); let rd=|p:&str|std::fs::read(p).unwrap(); let w:Vec<u32>=rd(&a[1]).chunks(4).map(|c|u32::from_le_bytes(c.try_into().unwrap())).collect(); let t:Vec<[u32;3]>=w.chunks(3).map(|c|[c[0],c[1],c[2]]).collect();
 let f:Vec<f64>=rd(&a[2]).chunks(4).map(|c|f32::from_le_bytes(c.try_into().unwrap()) as f64).collect(); let ms=meshlets(&t); let mut bare=0;
 for k in &ms { let p:Vec<[f64;3]>=k.vertices.iter().map(|&v|{let v=v as usize;[f[3*v],f[3*v+1],f[3*v+2]]}).collect(); if meshlet_cone(&k.triangles,&p)!=0{continue;}
  let mut n:Vec<[f64;3]>=vec![]; for q in &k.triangles { let [x,y,z]=q.map(|i|p[i as usize]); let e=[y[0]-x[0],y[1]-x[1],y[2]-x[2]]; let g=[z[0]-x[0],z[1]-x[1],z[2]-x[2]]; let c=[e[1]*g[2]-e[2]*g[1],e[2]*g[0]-e[0]*g[2],e[0]*g[1]-e[1]*g[0]]; let l=(c[0]*c[0]+c[1]*c[1]+c[2]*c[2]).sqrt(); if l>1e-12 {n.push(c.map(|x|x/l));}}
  if n.is_empty(){continue;} let mut s=[0f64;3]; for c in &n {for i in 0..3{s[i]+=c[i];}} let l=(s[0]*s[0]+s[1]*s[1]+s[2]*s[2]).sqrt(); if l<1e-6{continue;} let m=n.iter().map(|c|(c[0]*s[0]+c[1]*s[1]+c[2]*s[2])/l).fold(9f64,f64::min); if m>0.22{bare+=1;} }
 let m=ms.len(); let l:usize=ms.iter().map(|k|k.vertices.len()).sum(); println!("{} {} {} {}",m,l,(3+4*m+t.len()+l.div_ceil(2)+m.div_ceil(2)).next_multiple_of(4)*4,bare);}
