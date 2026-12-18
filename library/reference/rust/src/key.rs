//! Series identity.

use std::fmt;

/// Identifies one time series: a metric name plus a set of tags.
///
/// Contract:
/// - Tag order does not matter: `cpu{host=a,dc=x}` and `cpu{dc=x,host=a}` are the same
///   series. Two keys are equal exactly when their metric names are equal and their tag
///   sets are equal.
/// - `Eq`, `Hash` and `Ord` agree with each other: equal keys hash equally and compare
///   as `Ordering::Equal`, and different keys never compare as `Equal`.
/// - Ordering: by metric name first, then by the tags sorted by key, compared as a list
///   of `(key, value)` pairs (lexicographic, byte-wise string comparison; a list that is
///   a prefix of another sorts first, so `cpu` < `cpu{a=1}`).
/// - [`SeriesKey::tags`] returns the tags sorted by key.
/// - `Display` prints the metric followed by the tags sorted by key, e.g.
///   `cpu{dc=x,host=a}`, or just `cpu` when there are no tags.
///
/// `SeriesKey::new` does not validate names; [`crate::parse_series`] does.
#[derive(Debug, Clone, PartialEq, Eq, Hash, PartialOrd, Ord)]
pub struct SeriesKey {
    metric: String,
    tags: Vec<(String, String)>,
}

impl SeriesKey {
    /// Builds a key. Tags may be given in any order; keys must be unique (not checked).
    pub fn new(metric: impl Into<String>, mut tags: Vec<(String, String)>) -> SeriesKey {
        // Canonical form: sorted tags, so the derived Eq / Hash / Ord all agree.
        tags.sort();
        SeriesKey { metric: metric.into(), tags }
    }

    pub fn metric(&self) -> &str {
        &self.metric
    }

    /// The tags, sorted by key.
    pub fn tags(&self) -> &[(String, String)] {
        &self.tags
    }

    /// The value of tag `key`, if the series has it.
    pub fn tag(&self, key: &str) -> Option<&str> {
        self.tags.iter().find(|(k, _)| k == key).map(|(_, v)| v.as_str())
    }
}

impl fmt::Display for SeriesKey {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.metric)?;
        let tags = &self.tags;
        if !tags.is_empty() {
            f.write_str("{")?;
            for (i, (k, v)) in tags.iter().enumerate() {
                if i > 0 {
                    f.write_str(",")?;
                }
                write!(f, "{k}={v}")?;
            }
            f.write_str("}")?;
        }
        Ok(())
    }
}
