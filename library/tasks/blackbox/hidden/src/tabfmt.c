/* tabfmt - print delimited or whitespace-separated data as an aligned table. */
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const char *USAGE = "usage: tabfmt [OPTIONS] [FILE...]\n";

static const char *HELP =
    "usage: tabfmt [OPTIONS] [FILE...]\n"
    "Print tabular data as an aligned table.\n"
    "\n"
    "  -d, --delim CHAR      split fields on CHAR (default: runs of blanks)\n"
    "  -H, --no-header       input has no header row\n"
    "  -c, --columns LIST    columns to show (names, indexes, ranges)\n"
    "  -s, --sort KEYS       sort rows by KEYS (COL[:FLAGS], flags n r v)\n"
    "  -w, --max-width N     truncate cells wider than N\n"
    "  -S, --sep STR         column separator (default: two spaces)\n"
    "  -r, --rule            underline the header\n"
    "      --sum             add a SUM footer row\n"
    "      --avg             add an AVG footer row\n"
    "  -h, --help            show this help\n";

/* ---------- small helpers ---------- */
static void *xmalloc(size_t n) {
    void *p = malloc(n ? n : 1);
    if (!p) { fputs("tabfmt: out of memory\n", stderr); exit(1); }
    return p;
}
static void *xrealloc(void *p, size_t n) {
    p = realloc(p, n ? n : 1);
    if (!p) { fputs("tabfmt: out of memory\n", stderr); exit(1); }
    return p;
}
static char *xstrndup(const char *s, size_t n) {
    char *r = xmalloc(n + 1);
    memcpy(r, s, n);
    r[n] = 0;
    return r;
}

typedef struct { char *s; size_t len, cap; } Buf;
static void bput(Buf *b, const char *s, size_t n) {
    if (b->len + n + 1 > b->cap) {
        b->cap = (b->len + n + 1) * 2;
        b->s = xrealloc(b->s, b->cap);
    }
    memcpy(b->s + b->len, s, n);
    b->len += n;
    b->s[b->len] = 0;
}
static void bputc(Buf *b, char c) { bput(b, &c, 1); }

static int isdig(int c) { return c >= '0' && c <= '9'; }

/* ---------- unicode width ---------- */
static int cpwidth(unsigned cp) {
    if ((cp >= 0x0300 && cp <= 0x036F) || (cp >= 0x200B && cp <= 0x200F) || (cp >= 0xFE00 && cp <= 0xFE0F))
        return 0;
    if ((cp >= 0x1100 && cp <= 0x115F) || (cp >= 0x2E80 && cp <= 0x303E) || (cp >= 0x3041 && cp <= 0x33FF) ||
        (cp >= 0x3400 && cp <= 0x4DBF) || (cp >= 0x4E00 && cp <= 0x9FFF) || (cp >= 0xA000 && cp <= 0xA4CF) ||
        (cp >= 0xAC00 && cp <= 0xD7A3) || (cp >= 0xF900 && cp <= 0xFAFF) || (cp >= 0xFE30 && cp <= 0xFE4F) ||
        (cp >= 0xFF00 && cp <= 0xFF60) || (cp >= 0xFFE0 && cp <= 0xFFE6) || (cp >= 0x1F300 && cp <= 0x1F64F) ||
        (cp >= 0x1F900 && cp <= 0x1F9FF) || (cp >= 0x20000 && cp <= 0x3FFFD))
        return 2;
    return 1;
}
/* decode one UTF-8 char at s; returns byte length, sets *cp */
static int u8dec(const unsigned char *s, unsigned *cp) {
    if (s[0] < 0x80) { *cp = s[0]; return 1; }
    if ((s[0] & 0xE0) == 0xC0 && s[1]) { *cp = ((s[0] & 0x1F) << 6) | (s[1] & 0x3F); return 2; }
    if ((s[0] & 0xF0) == 0xE0 && s[1] && s[2]) {
        *cp = ((s[0] & 0x0F) << 12) | ((s[1] & 0x3F) << 6) | (s[2] & 0x3F);
        return 3;
    }
    if ((s[0] & 0xF8) == 0xF0 && s[1] && s[2] && s[3]) {
        *cp = ((s[0] & 0x07) << 18) | ((s[1] & 0x3F) << 12) | ((s[2] & 0x3F) << 6) | (s[3] & 0x3F);
        return 4;
    }
    *cp = 0xFFFD;
    return 1;
}
static int strwidth(const char *s) {
    int w = 0;
    unsigned cp;
    while (*s) {
        s += u8dec((const unsigned char *)s, &cp);
        w += cpwidth(cp);
    }
    return w;
}
/* truncate to at most maxw columns, using "…" (width 1) as the last column */
static char *truncate_cell(const char *s, int maxw) {
    if (maxw <= 0 || strwidth(s) <= maxw) return xstrndup(s, strlen(s));
    Buf b = {0};
    int w = 0;
    unsigned cp;
    const char *p = s;
    while (*p) {
        int n = u8dec((const unsigned char *)p, &cp);
        int cw = cpwidth(cp);
        if (w + cw > maxw - 1) break;
        bput(&b, p, n);
        w += cw;
        p += n;
    }
    bput(&b, "\xe2\x80\xa6", 3);
    return b.s;
}

/* ---------- numbers ---------- */
/* ^[+-]?([0-9]+(\.[0-9]*)?|\.[0-9]+)$ ; returns 1 if numeric, sets decimals */
static int numeric(const char *s, int *decimals) {
    const char *p = s;
    int intd = 0, fracd = 0, dot = 0;
    if (*p == '+' || *p == '-') p++;
    while (isdig(*p)) { p++; intd++; }
    if (*p == '.') {
        dot = 1;
        p++;
        while (isdig(*p)) { p++; fracd++; }
    }
    if (*p) return 0;
    if (intd == 0 && fracd == 0) return 0;
    (void)dot;
    if (decimals) *decimals = fracd;
    return 1;
}

/* ---------- data ---------- */
typedef struct { char **c; int n; } Row;
static Row *rows;
static int nrows, caprows;
static Row header;
static int have_header;

static void addrow(Row r) {
    if (nrows == caprows) {
        caprows = caprows ? caprows * 2 : 64;
        rows = xrealloc(rows, sizeof(Row) * caprows);
    }
    rows[nrows++] = r;
}

/* options */
static int opt_delim = -1; /* -1 = whitespace */
static int opt_noheader = 0;
static char *opt_columns = NULL;
static char *opt_sort = NULL;
static int opt_width = 0;
static const char *opt_sep = "  ";
static int opt_rule = 0, opt_sum = 0, opt_avg = 0;

static void addcell(Row *r, int *cap, char *s) {
    if (r->n == *cap) {
        *cap = *cap ? *cap * 2 : 8;
        r->c = xrealloc(r->c, sizeof(char *) * *cap);
    }
    r->c[r->n++] = s;
}

/* returns 0 ok (row may have n==0 meaning skip), -1 unterminated quote */
static int split_line(const char *line, size_t len, Row *out) {
    Row r = {0};
    int cap = 0;
    if (opt_delim < 0) {
        size_t i = 0;
        while (i < len) {
            while (i < len && (line[i] == ' ' || line[i] == '\t')) i++;
            if (i >= len) break;
            size_t st = i;
            while (i < len && line[i] != ' ' && line[i] != '\t') i++;
            addcell(&r, &cap, xstrndup(line + st, i - st));
        }
        *out = r;
        return 0;
    }
    char d = (char)opt_delim;
    size_t i = 0;
    for (;;) {
        Buf b = {0};
        bput(&b, "", 0);
        while (i < len && line[i] == ' ' && d != ' ') i++;
        if (i < len && line[i] == '"') {
            i++;
            for (;;) {
                if (i >= len) { free(b.s); *out = r; return -1; }
                if (line[i] == '"') {
                    if (i + 1 < len && line[i + 1] == '"') { bputc(&b, '"'); i += 2; continue; }
                    i++;
                    break;
                }
                bputc(&b, line[i]);
                i++;
            }
            size_t st = i;
            while (i < len && line[i] != d) i++;
            size_t e = i;
            while (e > st && line[e - 1] == ' ') e--;
            bput(&b, line + st, e - st);
        } else {
            size_t st = i;
            while (i < len && line[i] != d) i++;
            size_t e = i;
            while (e > st && line[e - 1] == ' ') e--;
            bput(&b, line + st, e - st);
        }
        addcell(&r, &cap, b.s);
        if (i < len && line[i] == d) { i++; continue; }
        break;
    }
    *out = r;
    return 0;
}

static void read_input(const char *name, FILE *f, const char *shown) {
    Buf b = {0};
    char tmp[65536];
    size_t n;
    while ((n = fread(tmp, 1, sizeof tmp, f)) > 0) bput(&b, tmp, n);
    bput(&b, "", 0);
    (void)name;
    size_t pos = 0;
    int lineno = 0, first = 1;
    while (pos < b.len) {
        char *nl = memchr(b.s + pos, '\n', b.len - pos);
        size_t end = nl ? (size_t)(nl - b.s) : b.len;
        size_t len = end - pos;
        lineno++;
        if (len > 0 && b.s[pos + len - 1] == '\r') len--;
        if (len > 0) {
            Row r;
            if (split_line(b.s + pos, len, &r) < 0) {
                fprintf(stderr, "tabfmt: %s:%d: unterminated quote\n", shown, lineno);
                exit(1);
            }
            if (r.n > 0) {
                if (first && !opt_noheader) {
                    if (!have_header) { header = r; have_header = 1; }
                } else {
                    addrow(r);
                }
                first = 0;
            }
        }
        pos = end + 1;
    }
    free(b.s);
}

/* ---------- columns ---------- */
static int ncols;
static char **colnames;

static int all_digits(const char *s, size_t n) {
    if (n == 0) return 0;
    for (size_t i = 0; i < n; i++)
        if (!isdig((unsigned char)s[i])) return 0;
    return 1;
}
/* parse decimal digit string with cap; returns value or -1 if > ncols */
static long digval(const char *s, size_t n) {
    long v = 0;
    for (size_t i = 0; i < n; i++) {
        v = v * 10 + (s[i] - '0');
        if (v > 1000000) return 1000001;
    }
    return v;
}

static void unknown_col(const char *s, size_t n) {
    fprintf(stderr, "tabfmt: unknown column '%.*s'\n", (int)n, s);
    exit(2);
}

/* resolve single column reference (name or index), 0-based, exits on error */
static int resolve(const char *s, size_t n) {
    if (all_digits(s, n)) {
        long v = digval(s, n);
        if (v < 1 || v > ncols) unknown_col(s, n);
        return (int)v - 1;
    }
    for (int j = 0; j < ncols; j++)
        if (strlen(colnames[j]) == n && memcmp(colnames[j], s, n) == 0) return j;
    unknown_col(s, n);
    return -1;
}

static int *sel;
static int nsel;
static void addsel(int j) {
    static int cap;
    if (nsel == cap) {
        cap = cap ? cap * 2 : 16;
        sel = xrealloc(sel, sizeof(int) * cap);
    }
    sel[nsel++] = j;
}

static void parse_columns(const char *list) {
    const char *p = list;
    for (;;) {
        const char *e = strchr(p, ',');
        size_t n = e ? (size_t)(e - p) : strlen(p);
        const char *dash = memchr(p, '-', n);
        if (dash && dash > p && all_digits(p, dash - p) &&
            (dash + 1 == p + n || all_digits(dash + 1, p + n - dash - 1))) {
            long a = digval(p, dash - p);
            long b = (dash + 1 == p + n) ? ncols : digval(dash + 1, p + n - dash - 1);
            if (a < 1 || a > ncols || b < 1 || b > ncols) unknown_col(p, n);
            if (a <= b)
                for (long j = a; j <= b; j++) addsel((int)j - 1);
            else
                for (long j = a; j >= b; j--) addsel((int)j - 1);
        } else {
            addsel(resolve(p, n));
        }
        if (!e) break;
        p = e + 1;
    }
}

/* ---------- sorting ---------- */
typedef struct { char *spec; int col; int num, rev, nat; } Key;
static Key *keys;
static int nkeys;

static void bad_key(const char *s, size_t n) {
    fprintf(stderr, "tabfmt: bad sort key '%.*s'\n", (int)n, s);
    exit(2);
}

/* syntax check at option time */
static void parse_keys_syntax(const char *list) {
    free(keys);
    keys = NULL;
    nkeys = 0;
    const char *p = list;
    for (;;) {
        const char *e = strchr(p, ',');
        size_t n = e ? (size_t)(e - p) : strlen(p);
        Key k = {0};
        k.spec = xstrndup(p, n);
        char *colon = strrchr(k.spec, ':');
        size_t cn = n;
        if (colon) {
            cn = colon - k.spec;
            const char *f = colon + 1;
            if (!*f) bad_key(p, n);
            for (; *f; f++) {
                if (*f == 'n' && !k.num) k.num = 1;
                else if (*f == 'r' && !k.rev) k.rev = 1;
                else if (*f == 'v' && !k.nat) k.nat = 1;
                else bad_key(p, n);
            }
            if (k.num && k.nat) bad_key(p, n);
        }
        if (cn == 0) bad_key(p, n);
        k.spec[cn] = 0;
        keys = xrealloc(keys, sizeof(Key) * (nkeys + 1));
        keys[nkeys++] = k;
        if (!e) break;
        p = e + 1;
    }
}

static const char *cell(const Row *r, int j) { return j < r->n ? r->c[j] : ""; }

static int natcmp(const char *a, const char *b) {
    const char *p = a, *q = b;
    while (*p && *q) {
        int dp = isdig((unsigned char)*p), dq = isdig((unsigned char)*q);
        const char *ps = p, *qs = q;
        if (dp) while (isdig((unsigned char)*p)) p++;
        else while (*p && !isdig((unsigned char)*p)) p++;
        if (dq) while (isdig((unsigned char)*q)) q++;
        else while (*q && !isdig((unsigned char)*q)) q++;
        size_t lp = p - ps, lq = q - qs;
        if (dp && dq) {
            while (lp > 0 && *ps == '0') { ps++; lp--; }
            while (lq > 0 && *qs == '0') { qs++; lq--; }
            if (lp != lq) return lp < lq ? -1 : 1;
            int c = memcmp(ps, qs, lp);
            if (c) return c < 0 ? -1 : 1;
        } else {
            size_t m = lp < lq ? lp : lq;
            int c = memcmp(ps, qs, m);
            if (c) return c < 0 ? -1 : 1;
            if (lp != lq) return lp < lq ? -1 : 1;
        }
    }
    if (*p || *q) return *p ? 1 : -1;
    int c = strcmp(a, b);
    return c < 0 ? -1 : c > 0;
}

static int keycmp(const Row *x, const Row *y) {
    for (int i = 0; i < nkeys; i++) {
        const char *a = cell(x, keys[i].col), *b = cell(y, keys[i].col);
        int c;
        if (keys[i].num) {
            int na = numeric(a, NULL), nb = numeric(b, NULL);
            if (!na && !nb) c = 0;
            else if (!na) c = -1;
            else if (!nb) c = 1;
            else {
                double da = strtod(a, NULL), db = strtod(b, NULL);
                c = da < db ? -1 : da > db;
            }
        } else if (keys[i].nat) {
            c = natcmp(a, b);
        } else {
            c = strcmp(a, b);
            c = c < 0 ? -1 : c > 0;
        }
        if (keys[i].rev) c = -c;
        if (c) return c;
    }
    return 0;
}

static void msort(Row *a, Row *tmp, int n) {
    if (n < 2) return;
    int h = n / 2;
    msort(a, tmp, h);
    msort(a + h, tmp, n - h);
    int i = 0, j = h, k = 0;
    while (i < h && j < n) {
        if (keycmp(&a[j], &a[i]) < 0) tmp[k++] = a[j++];
        else tmp[k++] = a[i++];
    }
    while (i < h) tmp[k++] = a[i++];
    while (j < n) tmp[k++] = a[j++];
    memcpy(a, tmp, sizeof(Row) * n);
}

/* ---------- options ---------- */
static void usage_err(const char *fmt, const char *arg) {
    fprintf(stderr, fmt, arg);
    fputs(USAGE, stderr);
    exit(2);
}

static void set_width(const char *v) {
    size_t n = strlen(v);
    long x = all_digits(v, n) ? digval(v, n) : -1;
    if (x < 1 || x > 1000) {
        fprintf(stderr, "tabfmt: invalid width '%s'\n", v);
        exit(2);
    }
    opt_width = (int)x;
}

static void set_delim(const char *v) {
    if (strcmp(v, "\\t") == 0) { opt_delim = '\t'; return; }
    if (strlen(v) != 1) {
        fputs("tabfmt: delimiter must be a single character\n", stderr);
        exit(2);
    }
    opt_delim = (unsigned char)v[0];
}

int main(int argc, char **argv) {
    const char **files = xmalloc(sizeof(char *) * (argc + 1));
    int nfiles = 0, dashdash = 0;
    for (int i = 1; i < argc; i++) {
        char *a = argv[i];
        if (dashdash || a[0] != '-' || a[1] == 0) { files[nfiles++] = a; continue; }
        if (strcmp(a, "--") == 0) { dashdash = 1; continue; }
        /* option with value? */
        const char *val = NULL;
        int which = 0; /* d c s w S */
        int haseq = 0;
        if (a[1] == '-') {
            char *eq = strchr(a, '=');
            size_t nl = eq ? (size_t)(eq - a) : strlen(a);
            haseq = eq != NULL;
            struct { const char *name; int code; } L[] = {
                {"--delim", 'd'}, {"--columns", 'c'}, {"--sort", 's'}, {"--max-width", 'w'}, {"--sep", 'S'},
                {"--no-header", 'H'}, {"--rule", 'r'}, {"--sum", 1}, {"--avg", 2}, {"--help", 'h'}};
            for (size_t k = 0; k < sizeof L / sizeof L[0]; k++)
                if (strlen(L[k].name) == nl && strncmp(a, L[k].name, nl) == 0) which = L[k].code;
            if (!which) usage_err("tabfmt: unknown option '%s'\n", a);
            if (strchr("dcswS", which) && which > 2) {
                if (haseq) val = eq + 1;
                else if (i + 1 < argc) val = argv[++i];
                else usage_err("tabfmt: option '%s' requires an argument\n", a);
            } else if (haseq) {
                usage_err("tabfmt: unknown option '%s'\n", a);
            }
        } else {
            char c = a[1];
            if (strchr("dcswS", c)) {
                which = c;
                if (a[2]) val = a + 2;
                else if (i + 1 < argc) val = argv[++i];
                else usage_err("tabfmt: option '%s' requires an argument\n", a);
            } else if (strchr("Hrh", c) && a[2] == 0) {
                which = c;
            } else {
                usage_err("tabfmt: unknown option '%s'\n", a);
            }
        }
        switch (which) {
        case 'd': set_delim(val); break;
        case 'c': opt_columns = (char *)val; break;
        case 's': opt_sort = (char *)val; parse_keys_syntax(val); break;
        case 'w': set_width(val); break;
        case 'S': opt_sep = val; break;
        case 'H': opt_noheader = 1; break;
        case 'r': opt_rule = 1; break;
        case 1: opt_sum = 1; break;
        case 2: opt_avg = 1; break;
        case 'h': fputs(HELP, stdout); return 0;
        }
    }
    if (nfiles == 0) files[nfiles++] = "-";

    for (int i = 0; i < nfiles; i++) {
        if (strcmp(files[i], "-") == 0) {
            read_input(files[i], stdin, "<stdin>");
        } else {
            FILE *f = fopen(files[i], "rb");
            if (!f) {
                fprintf(stderr, "tabfmt: cannot open '%s': %s\n", files[i], strerror(errno));
                return 1;
            }
            read_input(files[i], f, files[i]);
            fclose(f);
        }
    }

    /* column count and names */
    ncols = have_header ? header.n : 0;
    for (int i = 0; i < nrows; i++)
        if (rows[i].n > ncols) ncols = rows[i].n;
    colnames = xmalloc(sizeof(char *) * (ncols + 1));
    for (int j = 0; j < ncols; j++) {
        if (have_header && j < header.n) colnames[j] = header.c[j];
        else {
            char t[16];
            snprintf(t, sizeof t, "%d", j + 1);
            colnames[j] = xstrndup(t, strlen(t));
        }
    }
    if (opt_columns) parse_columns(opt_columns);
    else
        for (int j = 0; j < ncols; j++) addsel(j);
    for (int i = 0; i < nkeys; i++) keys[i].col = resolve(keys[i].spec, strlen(keys[i].spec));

    if (!have_header && nrows == 0) return 0;

    if (nkeys > 0) {
        Row *tmp = xmalloc(sizeof(Row) * (nrows + 1));
        msort(rows, tmp, nrows);
        free(tmp);
    }

    /* numeric columns */
    int *isnum = xmalloc(sizeof(int) * (nsel + 1));
    for (int k = 0; k < nsel; k++) {
        int cnt = 0, ok = 1;
        for (int i = 0; i < nrows && ok; i++) {
            const char *v = cell(&rows[i], sel[k]);
            if (!*v) continue;
            if (numeric(v, NULL)) cnt++;
            else ok = 0;
        }
        isnum[k] = ok && cnt > 0;
    }

    /* footers */
    int nfoot = (opt_sum ? 1 : 0) + (opt_avg ? 1 : 0);
    char ***foot = xmalloc(sizeof(char **) * 2);
    for (int f = 0; f < nfoot; f++) {
        int is_avg = (f == 1) || !opt_sum;
        foot[f] = xmalloc(sizeof(char *) * (nsel + 1));
        for (int k = 0; k < nsel; k++) {
            if (!isnum[k]) {
                foot[f][k] = xstrndup("", 0);
                continue;
            }
            double sum = 0;
            int cnt = 0, maxdec = 0;
            for (int i = 0; i < nrows; i++) {
                const char *v = cell(&rows[i], sel[k]);
                int dec;
                if (!*v) continue;
                numeric(v, &dec);
                if (dec > maxdec) maxdec = dec;
                sum += strtod(v, NULL);
                cnt++;
            }
            char t[512];
            if (is_avg) snprintf(t, sizeof t, "%.*f", maxdec + 2, sum / cnt);
            else snprintf(t, sizeof t, "%.*f", maxdec, sum);
            foot[f][k] = xstrndup(t, strlen(t));
        }
        if (nsel > 0 && !isnum[0]) {
            free(foot[f][0]);
            foot[f][0] = xstrndup(is_avg ? "AVG" : "SUM", 3);
        }
    }

    /* build display grid: header (optional), rows, footers */
    int show_header = !opt_noheader;
    int nlines = (show_header ? 1 : 0) + nrows + nfoot;
    char ***grid = xmalloc(sizeof(char **) * (nlines + 1));
    int g = 0;
    if (show_header) {
        grid[g] = xmalloc(sizeof(char *) * (nsel + 1));
        for (int k = 0; k < nsel; k++) grid[g][k] = truncate_cell(colnames[sel[k]], opt_width);
        g++;
    }
    for (int i = 0; i < nrows; i++, g++) {
        grid[g] = xmalloc(sizeof(char *) * (nsel + 1));
        for (int k = 0; k < nsel; k++) grid[g][k] = truncate_cell(cell(&rows[i], sel[k]), opt_width);
    }
    for (int f = 0; f < nfoot; f++, g++) {
        grid[g] = xmalloc(sizeof(char *) * (nsel + 1));
        for (int k = 0; k < nsel; k++) grid[g][k] = truncate_cell(foot[f][k], opt_width);
    }
    int *wd = xmalloc(sizeof(int) * (nsel + 1));
    for (int k = 0; k < nsel; k++) {
        wd[k] = 0;
        for (int l = 0; l < nlines; l++) {
            int w = strwidth(grid[l][k]);
            if (w > wd[k]) wd[k] = w;
        }
    }

    Buf out = {0};
    Buf line = {0};
#define FLUSHLINE()                                                   \
    do {                                                              \
        while (line.len > 0 && line.s[line.len - 1] == ' ') line.len--; \
        bput(&out, line.s ? line.s : "", line.len);                   \
        bputc(&out, '\n');                                            \
        line.len = 0;                                                 \
    } while (0)
#define RULE()                                                         \
    do {                                                               \
        for (int k = 0; k < nsel; k++) {                               \
            if (k) bput(&line, opt_sep, strlen(opt_sep));              \
            for (int x = 0; x < wd[k]; x++) bputc(&line, '-');         \
        }                                                              \
        FLUSHLINE();                                                   \
    } while (0)

    for (int l = 0; l < nlines; l++) {
        if (l == nlines - nfoot && nfoot > 0) RULE();
        for (int k = 0; k < nsel; k++) {
            if (k) bput(&line, opt_sep, strlen(opt_sep));
            const char *c = grid[l][k];
            int pad = wd[k] - strwidth(c);
            int right = isnum[k];
            if (l >= nlines - nfoot && k == 0 && !isnum[0]) right = 0;
            if (right)
                for (int x = 0; x < pad; x++) bputc(&line, ' ');
            bput(&line, c, strlen(c));
            if (!right)
                for (int x = 0; x < pad; x++) bputc(&line, ' ');
        }
        FLUSHLINE();
        if (l == 0 && show_header && opt_rule) RULE();
    }
    fwrite(out.s ? out.s : "", 1, out.len, stdout);
    return 0;
}
