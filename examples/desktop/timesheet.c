/* Timesheet: an original command-line program for testing the desktop flow. It reads entries like
   "2026-03-02 09:15-12:00 garden 45" (45 is minutes of break, optional) from standard input and prints one report. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MAX_ROWS 200
#define MAX_PROJECTS 20
typedef struct { int year, month, day, start, end, rest, project; } Row;
typedef struct { Row rows[MAX_ROWS]; int count; char projects[MAX_PROJECTS][16]; int project_count; int skipped; int rounding; } Sheet;
typedef int (*Report)(Sheet *);

/* reading */
int two_digits(const char *p) { return p[0] >= '0' && p[0] <= '9' && p[1] >= '0' && p[1] <= '9' ? (p[0] - '0') * 10 + p[1] - '0' : -1; }
int read_clock(const char *p) { int h = two_digits(p), m = p[2] == ':' ? two_digits(p + 3) : -1; return h < 0 || h > 24 || m < 0 || m > 59 || (h == 24 && m) ? -1 : h * 60 + m; }
int is_leap(int y) { return (y % 4 == 0 && y % 100 != 0) || y % 400 == 0; }
int days_in(int y, int m) { static const int days[] = {31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31}; return m == 2 && is_leap(y) ? 29 : days[m - 1]; }
int read_date(const char *p, Row *r) {
    int a = two_digits(p), b = two_digits(p + 2);
    if (a < 0 || b < 0 || p[4] != '-' || p[7] != '-') return 0;
    r->year = a * 100 + b; r->month = two_digits(p + 5); r->day = two_digits(p + 8);
    return r->year >= 1970 && r->month >= 1 && r->month <= 12 && r->day >= 1 && r->day <= days_in(r->year, r->month);
}
int project_index(Sheet *s, const char *name) {
    int i;
    for (i = 0; i < s->project_count; i++) if (!strcmp(s->projects[i], name)) return i;
    if (s->project_count >= MAX_PROJECTS) return -1;
    strcpy(s->projects[s->project_count], name);
    return s->project_count++;
}
int read_row(Sheet *s, const char *line) {
    Row r; char date[16], span[16], name[16]; int rest = 0;
    if (s->count >= MAX_ROWS || sscanf(line, "%15s %15s %15s %d", date, span, name, &rest) < 3) return 0;
    if (strlen(date) != 10 || !read_date(date, &r) || strlen(span) != 11 || span[5] != '-') return 0;
    r.start = read_clock(span); r.end = read_clock(span + 6);
    if (r.start < 0 || r.end < 0 || rest < 0) return 0;
    r.rest = rest; r.project = project_index(s, name);
    if (r.project < 0) return 0;
    s->rows[s->count++] = r;
    return 1;
}
void read_sheet(Sheet *s) {
    char line[200];
    while (fgets(line, sizeof line, stdin)) if (line[0] != '#' && line[0] != '\n' && line[0] != '\r' && !read_row(s, line)) s->skipped++;
}

/* rules */
int weekday(int y, int m, int d) { static const int shift[] = {0, 3, 2, 5, 0, 3, 5, 1, 4, 6, 2, 4}; if (m < 3) y--; return (y + y / 4 - y / 100 + y / 400 + shift[m - 1] + d) % 7; }
int required_break(int minutes) { return minutes > 540 ? 45 : minutes > 360 ? 30 : 0; }
int round_minutes(int minutes, int step) { return step > 1 ? (minutes + step / 2) / step * step : minutes; }
int worked(Sheet *s, Row *r) {
    int span = r->end - r->start, rest;
    if (span < 0) span += 1440;
    rest = required_break(span);
    if (r->rest > rest) rest = r->rest;
    return round_minutes(span > rest ? span - rest : 0, s->rounding);
}
int night_minutes(Row *r) {
    int t = r->start, end = r->end < r->start ? r->end + 1440 : r->end, n = 0;
    for (; t < end; t++) { int m = t % 1440; n += m >= 1320 || m < 360; }
    return n;
}
int pay_percent(Row *r) { int d = weekday(r->year, r->month, r->day); return d == 0 ? 150 : d == 6 ? 125 : 100; }
int weighted(Sheet *s, Row *r) { return worked(s, r) * pay_percent(r) / 100 + night_minutes(r) / 4; }
int same_day(Row *a, Row *b) { return a->year == b->year && a->month == b->month && a->day == b->day; }

/* reports */
void print_time(int minutes) { printf("%d:%02d", minutes / 60, minutes % 60); }
const char *day_name(int d) { static const char *const names[] = {"Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"}; return names[d]; }
int report_days(Sheet *s) {
    int i, j;
    for (i = 0; i < s->count; i++) {
        int sum = 0; Row *r = &s->rows[i];
        for (j = 0; j < i && !same_day(&s->rows[j], r); j++) ;
        if (j < i) continue;
        for (j = i; j < s->count; j++) if (same_day(&s->rows[j], r)) sum += worked(s, &s->rows[j]);
        printf("%s %04d-%02d-%02d ", day_name(weekday(r->year, r->month, r->day)), r->year, r->month, r->day); print_time(sum); printf("%s\n", sum > 600 ? " long day" : "");
    }
    return 0;
}
int report_projects(Sheet *s) {
    int i, j, total = 0;
    for (i = 0; i < s->count; i++) total += worked(s, &s->rows[i]);
    for (j = 0; j < s->project_count; j++) {
        int sum = 0;
        for (i = 0; i < s->count; i++) if (s->rows[i].project == j) sum += worked(s, &s->rows[i]);
        printf("%-15s ", s->projects[j]); print_time(sum); printf(" %d%%\n", total ? sum * 100 / total : 0);
    }
    return 0;
}
int report_pay(Sheet *s) {
    int i, sum = 0;
    for (i = 0; i < s->count; i++) sum += weighted(s, &s->rows[i]);
    printf("paid time "); print_time(sum); printf("\n");
    return 0;
}
int overlap(Row *a, Row *b) { int ae = a->end < a->start ? a->end + 1440 : a->end, be = b->end < b->start ? b->end + 1440 : b->end; return same_day(a, b) && a->start < be && b->start < ae; }
int report_check(Sheet *s) {
    int i, j, bad = 0;
    for (i = 0; i < s->count; i++) for (j = i + 1; j < s->count; j++) if (overlap(&s->rows[i], &s->rows[j])) { printf("entries %d and %d overlap\n", i + 1, j + 1); bad++; }
    if (!bad) puts("no overlaps");
    return bad ? 3 : 0;
}

static const struct { const char *name; Report run; } reports[] = {{"days", report_days}, {"projects", report_projects}, {"pay", report_pay}, {"check", report_check}};
Report find_report(const char *name) { unsigned i; for (i = 0; i < sizeof reports / sizeof *reports; i++) if (!strcmp(reports[i].name, name)) return reports[i].run; return NULL; }
int usage(void) { fputs("usage: timesheet days|projects|pay|check [rounding minutes]\n", stderr); return 2; }

int main(int argc, char **argv) {
    static Sheet sheet; Report run; int code;
    if (argc < 2 || argc > 3 || !(run = find_report(argv[1]))) return usage();
    if (argc == 3 && ((sheet.rounding = atoi(argv[2])) < 1 || sheet.rounding > 60)) return usage();
    read_sheet(&sheet);
    code = run(&sheet);
    if (sheet.skipped) fprintf(stderr, "%d lines skipped\n", sheet.skipped);
    return code;
}
