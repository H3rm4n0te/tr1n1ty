//! In-memory store of series and their points.

use std::collections::{BTreeMap, HashMap};

use crate::error::Error;
use crate::key::SeriesKey;
use crate::record::Record;

/// All points, grouped by series. A series maps timestamp -> value; samples with the same
/// series and timestamp are summed when they are inserted.
#[derive(Debug, Default, Clone, PartialEq, Eq)]
pub struct Store {
    series: HashMap<SeriesKey, BTreeMap<i64, i64>>,
}

/// One rollup bucket: the points with `start <= ts < start + width`.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Bucket {
    pub start: i64,
    pub count: u64,
    pub sum: i64,
    pub min: i64,
    pub max: i64,
}

impl Store {
    pub fn new() -> Store {
        Store::default()
    }

    /// Adds one sample. If the series already has a point at `rec.ts`, the value is added
    /// to it. If that sum does not fit in an `i64`, returns `Err(Error::Overflow)` and the
    /// store is unchanged.
    pub fn insert(&mut self, rec: Record) -> Result<(), Error> {
        let points = self.series.entry(rec.key).or_default();
        match points.get_mut(&rec.ts) {
            Some(v) => *v = v.checked_add(rec.value).ok_or(Error::Overflow)?,
            None => {
                points.insert(rec.ts, rec.value);
            }
        }
        Ok(())
    }

    /// Inserts every point of `other` (as if each were passed to [`Store::insert`]).
    /// On `Err(Error::Overflow)` the store may already contain some of `other`'s points.
    pub fn merge(&mut self, other: Store) -> Result<(), Error> {
        for (key, points) in other.series {
            for (ts, value) in points {
                self.insert(Record { ts, key: key.clone(), value })?;
            }
        }
        Ok(())
    }

    /// Number of series.
    pub fn len(&self) -> usize {
        self.series.len()
    }

    pub fn is_empty(&self) -> bool {
        self.series.is_empty()
    }

    /// Total number of points (distinct (series, timestamp) pairs).
    pub fn points(&self) -> usize {
        self.series.values().map(|p| p.len()).sum()
    }

    /// All series keys, in ascending `Ord` order.
    pub fn keys(&self) -> Vec<&SeriesKey> {
        let mut keys: Vec<&SeriesKey> = self.series.keys().collect();
        keys.sort();
        keys
    }

    /// The points of one series (timestamp -> value), if it exists.
    pub fn series(&self, key: &SeriesKey) -> Option<&BTreeMap<i64, i64>> {
        self.series.get(key)
    }

    /// Iterates over every series and its points, in no particular order.
    pub fn iter(&self) -> impl Iterator<Item = (&SeriesKey, &BTreeMap<i64, i64>)> {
        self.series.iter()
    }

    /// Rolls one series up into buckets of `width` time units.
    ///
    /// - Only points with `from <= ts < to` are used when `range` is `Some((from, to))`
    ///   (an empty result if `from >= to`); all points when it is `None`.
    /// - A point belongs to the bucket whose `start` is the largest multiple of `width`
    ///   that is `<= ts` (so with width 10, ts -1 is in the bucket starting at -10).
    /// - Returns only non-empty buckets, ascending by `start`. Unknown series: `Ok(vec![])`.
    /// - `width <= 0`: `Err(Error::BadWidth(width))`.
    /// - If a bucket's sum (the exact total of its values) does not fit in an `i64`, or a
    ///   bucket's start does not fit in an `i64` (possible near `i64::MIN`), the result is
    ///   `Err(Error::Overflow)`.
    pub fn rollup(&self, key: &SeriesKey, width: i64, range: Option<(i64, i64)>) -> Result<Vec<Bucket>, Error> {
        if width <= 0 {
            return Err(Error::BadWidth(width));
        }
        let mut out: Vec<Bucket> = Vec::new();
        // Exact sums (i128), checked against i64 at the end of each bucket.
        let mut sums: Vec<i128> = Vec::new();
        let points = match self.series.get(key) {
            Some(p) => p,
            None => return Ok(out),
        };
        let selected: Box<dyn Iterator<Item = (&i64, &i64)>> = match range {
            Some((from, to)) if from >= to => return Ok(out),
            Some((from, to)) => Box::new(points.range(from..to)),
            None => Box::new(points.iter()),
        };
        for (&ts, &v) in selected {
            let start = ts.div_euclid(width).checked_mul(width).ok_or(Error::Overflow)?;
            match out.last_mut() {
                Some(b) if b.start == start => {
                    b.count += 1;
                    *sums.last_mut().unwrap() += v as i128;
                    b.min = b.min.min(v);
                    b.max = b.max.max(v);
                }
                _ => {
                    out.push(Bucket { start, count: 1, sum: v, min: v, max: v });
                    sums.push(v as i128);
                }
            }
        }
        for (b, sum) in out.iter_mut().zip(sums) {
            b.sum = i64::try_from(sum).map_err(|_| Error::Overflow)?;
        }
        Ok(out)
    }
}
