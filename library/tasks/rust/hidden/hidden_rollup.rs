use std::time::{Duration, Instant};

use pulse::*;

fn key(metric: &str) -> SeriesKey {
    SeriesKey::new(metric, Vec::new())
}

fn store(points: &[(i64, i64)]) -> Store {
    let mut s = Store::new();
    for &(ts, value) in points {
        s.insert(Record { ts, key: key("m"), value }).unwrap();
    }
    s
}

fn b(start: i64, count: u64, sum: i64, min: i64, max: i64) -> Bucket {
    Bucket { start, count, sum, min, max }
}

#[test]
fn negative_timestamps() {
    let s = store(&[(-15, 1), (-10, 2), (-1, 3), (0, 4), (9, 5), (10, -6)]);
    assert_eq!(
        s.rollup(&key("m"), 10, None).unwrap(),
        vec![b(-20, 1, 1, 1, 1), b(-10, 2, 5, 2, 3), b(0, 2, 9, 4, 5), b(10, 1, -6, -6, -6)]
    );
    let s = store(&[(-8, 1), (-7, 2), (-1, 3), (6, 4), (7, 5)]);
    assert_eq!(
        s.rollup(&key("m"), 7, None).unwrap(),
        vec![b(-14, 1, 1, 1, 1), b(-7, 2, 5, 2, 3), b(0, 1, 4, 4, 4), b(7, 1, 5, 5, 5)]
    );
    assert_eq!(s.rollup(&key("m"), 1000, None).unwrap(), vec![b(-1000, 3, 6, 1, 3), b(0, 2, 9, 4, 5)]);
}

#[test]
fn range_is_half_open() {
    let pts: Vec<(i64, i64)> = (0..=10).map(|i| (i * 10, i)).collect();
    let s = store(&pts);
    assert_eq!(s.rollup(&key("m"), 100, Some((20, 60))).unwrap(), vec![b(0, 4, 2 + 3 + 4 + 5, 2, 5)]);
    assert_eq!(s.rollup(&key("m"), 100, Some((-5, 0))).unwrap(), vec![]);
    assert_eq!(s.rollup(&key("m"), 100, Some((60, 20))).unwrap(), vec![]);
    assert_eq!(s.rollup(&key("m"), 100, Some((50, 50))).unwrap(), vec![]);
    assert_eq!(s.rollup(&key("m"), 50, Some((i64::MIN, i64::MAX))).unwrap(), vec![b(0, 5, 10, 0, 4), b(50, 5, 35, 5, 9), b(100, 1, 10, 10, 10)]);
    assert_eq!(s.rollup(&key("nope"), 10, None).unwrap(), vec![]);
}

#[test]
fn bad_width() {
    let s = store(&[(1, 1)]);
    assert_eq!(s.rollup(&key("m"), 0, None), Err(Error::BadWidth(0)));
    assert_eq!(s.rollup(&key("m"), -5, None), Err(Error::BadWidth(-5)));
    assert_eq!(s.rollup(&key("m"), i64::MIN, Some((0, 10))), Err(Error::BadWidth(i64::MIN)));
}

#[test]
fn overflow() {
    // rollup: exact bucket sums
    let s = store(&[(1, i64::MAX), (2, 1)]);
    assert_eq!(s.rollup(&key("m"), 10, None), Err(Error::Overflow));
    assert_eq!(s.rollup(&key("m"), 1, None).unwrap(), vec![b(1, 1, i64::MAX, i64::MAX, i64::MAX), b(2, 1, 1, 1, 1)]);
    let s = store(&[(1, i64::MAX), (2, 1), (3, -1)]);
    assert_eq!(s.rollup(&key("m"), 10, None).unwrap(), vec![b(0, 3, i64::MAX, -1, i64::MAX)]);
    let s = store(&[(1, i64::MIN), (2, -1)]);
    assert_eq!(s.rollup(&key("m"), 10, None), Err(Error::Overflow));

    // insert: same series + timestamp sums, overflow leaves the store unchanged
    let mut s = store(&[(5, i64::MAX)]);
    assert_eq!(s.insert(Record { ts: 5, key: key("m"), value: 1 }), Err(Error::Overflow));
    assert_eq!(s.series(&key("m")).unwrap().get(&5), Some(&i64::MAX));
    assert_eq!(s.points(), 1);
    s.insert(Record { ts: 5, key: key("m"), value: -1 }).unwrap();
    assert_eq!(s.series(&key("m")).unwrap().get(&5), Some(&(i64::MAX - 1)));
    let mut s = store(&[(5, i64::MIN)]);
    assert_eq!(s.insert(Record { ts: 5, key: key("m"), value: -1 }), Err(Error::Overflow));
    assert_eq!(s.series(&key("m")).unwrap().get(&5), Some(&i64::MIN));
    let mut other = Store::new();
    other.insert(Record { ts: 5, key: key("m"), value: -5 }).unwrap();
    assert_eq!(s.merge(other), Err(Error::Overflow));
}

#[test]
fn bucket_start_out_of_range() {
    let s = store(&[(i64::MIN, 1)]);
    assert_eq!(s.rollup(&key("m"), 7, None), Err(Error::Overflow));
    assert_eq!(s.rollup(&key("m"), 2, None).unwrap(), vec![b(i64::MIN, 1, 1, 1, 1)]);
    assert_eq!(s.rollup(&key("m"), i64::MAX, None), Err(Error::Overflow));
    let s = store(&[(i64::MAX, 1), (i64::MIN + 1, 2)]);
    assert_eq!(
        s.rollup(&key("m"), i64::MAX, None).unwrap(),
        vec![b(i64::MIN + 1, 1, 2, 2, 2), b(i64::MAX, 1, 1, 1, 1)]
    );
    assert_eq!(s.rollup(&key("m"), 10, Some((0, i64::MAX))).unwrap(), vec![]);
    assert_eq!(s.rollup(&key("m"), 10, Some((1, i64::MAX))).unwrap(), vec![]);
    assert_eq!(s.rollup(&key("m"), 10, None), Err(Error::Overflow));
    let s = store(&[(i64::MAX, 1), (i64::MIN + 9, 2)]);
    assert_eq!(s.rollup(&key("m"), 10, None).unwrap(), vec![b(i64::MIN + 8, 1, 2, 2, 2), b(i64::MAX - 7, 1, 1, 1, 1)]);
}

#[test]
fn insert_is_not_quadratic() {
    let t = Instant::now();
    let mut s = Store::new();
    for i in 0..100_000i64 {
        s.insert(Record { ts: i, key: key("m"), value: 1 }).unwrap();
    }
    let mut other = Store::new();
    for i in 0..100_000i64 {
        other.insert(Record { ts: i * 2, key: key("m"), value: 1 }).unwrap();
    }
    s.merge(other).unwrap();
    assert_eq!(s.points(), 150_000);
    assert!(t.elapsed() < Duration::from_secs(8), "took {:?}", t.elapsed());
}
