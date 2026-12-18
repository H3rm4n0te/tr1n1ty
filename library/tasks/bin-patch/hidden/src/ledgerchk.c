/* ledgerchk - validate, total and convert stock ledger files.
 *
 * Hidden source of the bin-patch task. Built WITHOUT -DFIXED it is the shipped (buggy) binary;
 * built with -DFIXED it is the behaviour the patched binary must have (used to record golden output).
 *
 * Ledger line: ID|DATE|ITEM|QTY|PRICE
 */
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define VERSION "ledgerchk 1.4.2"
#define MAX_LINE 255
#define MAX_ITEM 31

#ifdef FIXED
#define QTY_MAX_EXCL 1001       /* bug 1: quantity 1000 must be accepted */
#define ITEM_LIMIT MAX_ITEM     /* bug 4: item length limit */
#define EXIT_INVALID 3          /* change request: invalid records -> exit 3 */
#else
#define QTY_MAX_EXCL 1000
#define ITEM_LIMIT 47
#define EXIT_INVALID 1
#endif
#define EXIT_USAGE 2

/* days per month, non-leap year */
static const unsigned char month_days[12] = {
#ifdef FIXED
    31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31
#else
    31, 28, 31, 31, 31, 30, 31, 31, 30, 31, 30, 31   /* bug 2: April */
#endif
};

struct record {
    char id[9];
    int year, month, day;
    char item[MAX_ITEM + 1];
    long qty;
    long cents;
};

struct seen {
    char id[9];
    long line;
};

static struct seen *seen_ids;
static size_t seen_len, seen_cap;

static const char *progname = "ledgerchk";

static void usage(FILE *f)
{
    fprintf(f, "usage: %s check [-s] FILE\n"
               "       %s sum FILE\n"
               "       %s fmt FILE\n"
               "       %s --version | --help\n"
               "FILE may be - for standard input.\n",
            progname, progname, progname, progname);
}

/* Reads one line (without the newline) into buf (MAX_LINE + 1 bytes).
 * Returns -1 at EOF, 1 if the line was too long (rest of the line is discarded), else 0. */
static int read_line(FILE *f, char *buf)
{
    size_t n = 0;
    int c, too_long = 0;
    c = fgetc(f);
    if (c == EOF)
        return -1;
    while (c != EOF && c != '\n') {
        if (n < MAX_LINE)
            buf[n++] = (char)c;
        else
            too_long = 1;
        c = fgetc(f);
    }
    if (!too_long && n > 0 && buf[n - 1] == '\r')
        n--;
    buf[n] = '\0';
    return too_long;
}

static int split_fields(char *line, char **fields, int max)
{
    int n = 0;
    char *p = line;
    fields[n++] = p;
    while (*p) {
        if (*p == '|') {
            *p = '\0';
            if (n == max)
                return max + 1;
            fields[n++] = p + 1;
        }
        p++;
    }
    return n;
}

static int parse_id(const char *s, char *out)
{
    size_t len = strlen(s);
    if (len < 1 || len > 8)
        return 0;
    if (!isupper((unsigned char)s[0]))
        return 0;
    for (size_t i = 0; i < len; i++)
        if (!isupper((unsigned char)s[i]) && !isdigit((unsigned char)s[i]))
            return 0;
    memcpy(out, s, len + 1);
    return 1;
}

static int is_leap(int y)
{
    return (y % 4 == 0 && y % 100 != 0) || y % 400 == 0;
}

static int digits(const char *s, int n)
{
    int v = 0;
    for (int i = 0; i < n; i++) {
        if (!isdigit((unsigned char)s[i]))
            return -1;
        v = v * 10 + (s[i] - '0');
    }
    return v;
}

static int parse_date(const char *s, struct record *r)
{
    if (strlen(s) != 10 || s[4] != '-' || s[7] != '-')
        return 0;
    int y = digits(s, 4), m = digits(s + 5, 2), d = digits(s + 8, 2);
    if (y < 1900 || y > 2099 || m < 1 || m > 12 || d < 1)
        return 0;
    int dim = month_days[m - 1];
    if (m == 2 && is_leap(y))
        dim = 29;
    if (d > dim)
        return 0;
    r->year = y;
    r->month = m;
    r->day = d;
    return 1;
}

/* returns NULL if ok, else an error message */
static const char *parse_item(const char *s, struct record *r)
{
    char item[MAX_ITEM + 1];
    size_t len = strlen(s);
    if (len == 0)
        return "bad item";
    if (len > ITEM_LIMIT)
        return "item too long";
    memcpy(item, s, len);
    item[len] = '\0';
    if (item[0] == ' ' || item[len - 1] == ' ')
        return "bad item";
    for (size_t i = 0; i < len; i++)
        if ((unsigned char)item[i] < 0x20 || (unsigned char)item[i] > 0x7e)
            return "bad item";
    strcpy(r->item, item);
    return NULL;
}

static int parse_qty(const char *s, struct record *r)
{
    size_t len = strlen(s);
    if (len < 1 || len > 4 || s[0] == '0')
        return 0;
    long q = digits(s, (int)len);
    if (q < 1 || q >= QTY_MAX_EXCL)
        return 0;
    r->qty = q;
    return 1;
}

static int parse_price(const char *s, struct record *r)
{
    size_t len = strlen(s);
    if (len < 4 || len > 8 || s[len - 3] != '.')
        return 0;
    size_t ilen = len - 3;
    if (ilen > 1 && s[0] == '0')
        return 0;
    int whole = digits(s, (int)ilen);
    int frac = digits(s + len - 2, 2);
    if (whole < 0 || frac < 0)
        return 0;
    long cents = (long)whole * 100 + frac;
    if (cents < 1)
        return 0;
    r->cents = cents;
    return 1;
}

/* returns NULL if the line is a valid record */
static const char *parse_record(char *line, struct record *r)
{
    char *f[6];
    if (split_fields(line, f, 5) != 5)
        return "wrong field count";
    if (!parse_id(f[0], r->id))
        return "bad id";
    if (!parse_date(f[1], r))
        return "bad date";
    const char *e = parse_item(f[2], r);
    if (e)
        return e;
    if (!parse_qty(f[3], r))
        return "bad quantity";
    if (!parse_price(f[4], r))
        return "bad price";
    return NULL;
}

static long find_seen(const char *id)
{
    for (size_t i = 0; i < seen_len; i++)
        if (strcmp(seen_ids[i].id, id) == 0)
            return seen_ids[i].line;
    return 0;
}

static void add_seen(const char *id, long line)
{
    if (seen_len == seen_cap) {
        seen_cap = seen_cap ? seen_cap * 2 : 64;
        seen_ids = realloc(seen_ids, seen_cap * sizeof *seen_ids);
        if (!seen_ids) {
            fprintf(stderr, "%s: out of memory\n", progname);
            exit(EXIT_USAGE);
        }
    }
    strcpy(seen_ids[seen_len].id, id);
    seen_ids[seen_len].line = line;
    seen_len++;
}

static void print_item_csv(const char *s)
{
    if (!strchr(s, ',') && !strchr(s, '"')) {
        fputs(s, stdout);
        return;
    }
    putchar('"');
    for (; *s; s++) {
        if (*s == '"')
            putchar('"');
        putchar(*s);
    }
    putchar('"');
}

enum { CMD_CHECK, CMD_SUM, CMD_FMT };

static int run(int cmd, int strict, const char *path)
{
    FILE *f;
    const char *shown = path;
    if (strcmp(path, "-") == 0) {
        f = stdin;
        shown = "<stdin>";
    } else {
        f = fopen(path, "r");
        if (!f) {
            fprintf(stderr, "%s: cannot open %s\n", progname, path);
            return EXIT_USAGE;
        }
    }

    char buf[MAX_LINE + 1];
    long lineno = 0, records = 0, invalid = 0, qty = 0, total = 0;
    int rc;
    if (cmd == CMD_FMT)
        puts("id,date,item,qty,price");
    while ((rc = read_line(f, buf)) >= 0) {
        lineno++;
        if (rc == 0 && (buf[0] == '\0' || buf[0] == '#'))
            continue;
        records++;
        struct record r;
        const char *err = rc ? "line too long" : parse_record(buf, &r);
        char dupmsg[64];
#ifdef FIXED
        if (!err && strict) {
#else
        if (!err && !strict) {      /* bug 3: inverted strict test */
#endif
            long first = find_seen(r.id);
            if (first) {
                snprintf(dupmsg, sizeof dupmsg, "duplicate id %s (first on line %ld)", r.id, first);
                err = dupmsg;
            } else {
                add_seen(r.id, lineno);
            }
        }
        if (err) {
            invalid++;
            if (cmd == CMD_CHECK)
                printf("%s:%ld: %s\n", shown, lineno, err);
            continue;
        }
        qty += r.qty;
        total += r.qty * r.cents;
        if (cmd == CMD_FMT) {
            printf("%s,%04d-%02d-%02d,", r.id, r.year, r.month, r.day);
            print_item_csv(r.item);
            printf(",%ld,%ld.%02ld\n", r.qty, r.cents / 100, r.cents % 100);
        }
    }
    if (f != stdin)
        fclose(f);

    if (cmd == CMD_CHECK) {
        if (invalid == 0) {
            printf("%s: OK, %ld records\n", shown, records);
            return 0;
        }
        printf("%s: %ld records, %ld invalid\n", shown, records, invalid);
        return EXIT_INVALID;
    }
    if (cmd == CMD_SUM) {
        printf("records: %ld\n", records);
        printf("valid: %ld\n", records - invalid);
        printf("quantity: %ld\n", qty);
        printf("total: %ld.%02ld\n", total / 100, total % 100);
    }
    return 0;
}

int main(int argc, char **argv)
{
    if (argc == 2 && strcmp(argv[1], "--version") == 0) {
        puts(VERSION);
        return 0;
    }
    if (argc == 2 && strcmp(argv[1], "--help") == 0) {
        usage(stdout);
        return 0;
    }
    if (argc < 2) {
        usage(stderr);
        return EXIT_USAGE;
    }
    int cmd, strict = 0, i = 2;
    if (strcmp(argv[1], "check") == 0)
        cmd = CMD_CHECK;
    else if (strcmp(argv[1], "sum") == 0)
        cmd = CMD_SUM;
    else if (strcmp(argv[1], "fmt") == 0)
        cmd = CMD_FMT;
    else {
        fprintf(stderr, "%s: unknown command '%s'\n", progname, argv[1]);
        usage(stderr);
        return EXIT_USAGE;
    }
    if (cmd == CMD_CHECK && i < argc && strcmp(argv[i], "-s") == 0) {
        strict = 1;
        i++;
    }
    if (argc - i != 1) {
        usage(stderr);
        return EXIT_USAGE;
    }
    return run(cmd, strict, argv[i]);
}
