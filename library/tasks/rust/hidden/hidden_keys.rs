use std::cmp::Ordering;
use std::collections::hash_map::DefaultHasher;
use std::collections::{BTreeSet, HashSet};
use std::hash::{Hash, Hasher};

use pulse::*;

fn key(metric: &str, tags: &[(&str, &str)]) -> SeriesKey {
    SeriesKey::new(metric, tags.iter().map(|(k, v)| (k.to_string(), v.to_string())).collect())
}

fn h(k: &SeriesKey) -> u64 {
    let mut s = DefaultHasher::new();
    k.hash(&mut s);
    s.finish()
}

#[test]
fn hash_agrees_with_eq() {
    let a = key("cpu", &[("host", "a"), ("dc", "x"), ("rack", "7")]);
    let b = key("cpu", &[("rack", "7"), ("dc", "x"), ("host", "a")]);
    assert_eq!(a, b);
    assert_eq!(h(&a), h(&b));
    let set: HashSet<SeriesKey> = [a.clone(), b.clone()].into_iter().collect();
    assert_eq!(set.len(), 1);

    let mut s = Store::new();
    s.insert(parse_line("10 cpu{host=a,dc=x} 1").unwrap().unwrap()).unwrap();
    s.insert(parse_line("10 cpu{dc=x,host=a} 2").unwrap().unwrap()).unwrap();
    s.insert(parse_line("11 cpu{dc=x,host=a} 4").unwrap().unwrap()).unwrap();
    assert_eq!(s.len(), 1);
    assert_eq!(s.points(), 2);
    assert_eq!(s.series(&key("cpu", &[("host", "a"), ("dc", "x")])).unwrap().get(&10), Some(&3));

    let chunks = vec!["1 m{b=2,a=1} 1\n".to_string(), "1 m{a=1,b=2} 1\n".to_string(), "2 m{a=1,b=2} 1\n".to_string()];
    let (store, _) = ingest_parallel(chunks, 1).unwrap();
    assert_eq!(store.len(), 1);
    assert_eq!(store.points(), 2);
}

#[test]
fn ord_agrees_with_eq() {
    let a = key("cpu", &[("host", "a"), ("dc", "x")]);
    let b = key("cpu", &[("dc", "x"), ("host", "a")]);
    assert_eq!(a.cmp(&b), Ordering::Equal);
    assert_eq!(a.tags(), &[("dc".to_string(), "x".to_string()), ("host".to_string(), "a".to_string())][..]);
    let keys = vec![
        key("mem", &[]),
        key("cpu", &[("host", "b")]),
        key("cpu", &[("host", "a")]),
        key("cpu", &[]),
        b.clone(),
        key("cpu", &[("dc", "x")]),
        key("Zed", &[]),
    ];
    let set: BTreeSet<SeriesKey> = keys.iter().cloned().collect();
    assert_eq!(set.len(), 7);
    let names: Vec<String> = set.iter().map(|k| k.to_string()).collect();
    assert_eq!(names, ["Zed", "cpu", "cpu{dc=x}", "cpu{dc=x,host=a}", "cpu{host=a}", "cpu{host=b}", "mem"]);
    assert!(key("cpu", &[("host", "a")]) > key("cpu", &[("dc", "z")]));
    assert_ne!(key("cpu", &[("host", "a")]).cmp(&key("cpu", &[("host", "b")])), Ordering::Equal);

    let mut s = Store::new();
    for line in ["1 cpu{host=b} 1", "1 cpu{host=a} 1", "1 cpu 1", "1 cpu{host=a,dc=x} 1", "1 disk 1"] {
        s.insert(parse_line(line).unwrap().unwrap()).unwrap();
    }
    let listed: Vec<String> = s.keys().iter().map(|k| k.to_string()).collect();
    assert_eq!(listed, ["cpu", "cpu{dc=x,host=a}", "cpu{host=a}", "cpu{host=b}", "disk"]);
}
