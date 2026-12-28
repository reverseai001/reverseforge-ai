/* Greenhouse planner: an original program for measuring searches and context packs. It reads simple commands from standard input. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

#define MAX_BEDS 24
#define MAX_LOG 64
typedef struct { char name[24]; int kind; double area; double moisture; int planted; int active; } Bed;
typedef struct { int day; int bed; double liters; uint32_t check; } Event;
typedef struct { Bed beds[MAX_BEDS]; int count; Event log[MAX_LOG]; int events; int today; double tank; } Garden;

/* text */
int is_blank(char c) { return c == ' ' || c == '\t' || c == '\r' || c == '\n'; }
const char *skip_blanks(const char *p) { while (is_blank(*p)) p++; return p; }
int read_word(const char **p, char *out, int cap) {
    const char *q = skip_blanks(*p); int n = 0;
    while (*q && !is_blank(*q)) { if (n < cap - 1) out[n++] = *q; q++; }
    out[n] = 0; *p = q; return n;
}
int read_number(const char **p, double *out) {
    char *end; const char *q = skip_blanks(*p); double v = strtod(q, &end);
    if (end == q) return 0;
    *p = end; *out = v; return 1;
}
int same_text(const char *a, const char *b) {
    while (*a && *b) { char x = *a | 32, y = *b | 32; if (x != y) return 0; a++; b++; }
    return *a == *b;
}

/* calendar */
int leap_year(int y) { return (y % 4 == 0 && y % 100 != 0) || y % 400 == 0; }
int month_days(int y, int m) { static const int d[] = {31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31}; return m == 2 && leap_year(y) ? 29 : d[m - 1]; }
int day_number(int y, int m, int d) { int n = d, i; for (i = 1; i < m; i++) n += month_days(y, i); for (i = 2000; i < y; i++) n += leap_year(i) ? 366 : 365; return n; }
int season_of(int day) { int d = day % 365; return d < 80 ? 3 : d < 172 ? 0 : d < 264 ? 1 : d < 355 ? 2 : 3; }

/* climate */
double clamp(double v, double lo, double hi) { return v < lo ? lo : v > hi ? hi : v; }
double base_temperature(int season) { static const double t[] = {14.5, 24.0, 12.5, 3.0}; return t[season & 3]; }
double temperature_on(int day) { double wave = (double)((day * 37) % 11) - 5.0; return base_temperature(season_of(day)) + wave * 0.6; }
int frost_risk(int day) { return temperature_on(day) < 2.5; }
double evaporation(int day, double area) { return area * clamp(temperature_on(day), 0, 40) * 0.085; }

/* beds */
Bed *bed_at(Garden *g, int i) { return i >= 0 && i < g->count ? &g->beds[i] : NULL; }
int find_bed(Garden *g, const char *name) { int i; for (i = 0; i < g->count; i++) if (same_text(g->beds[i].name, name)) return i; return -1; }
int add_bed(Garden *g, const char *name, int kind, double area) {
    Bed *b;
    if (g->count >= MAX_BEDS || find_bed(g, name) >= 0) return -1;
    b = &g->beds[g->count]; memset(b, 0, sizeof *b); strncpy(b->name, name, 23);
    b->kind = kind; b->area = clamp(area, 0.25, 50); b->moisture = 0.5; b->planted = g->today; b->active = 1;
    return g->count++;
}
double crop_factor(int kind) { switch (kind) { case 0: return 1.0; case 1: return 1.35; case 2: return 0.7; case 3: return 1.15; default: return 0.9; } }
int crop_days(int kind) { switch (kind) { case 0: return 60; case 1: return 85; case 2: return 45; case 3: return 110; default: return 70; } }
int crop_kind(const char *s) { static const char *names[] = {"lettuce", "tomato", "radish", "pepper"}; int i; for (i = 0; i < 4; i++) if (same_text(names[i], s)) return i; return -1; }
double growth(Garden *g, Bed *b) { return clamp((double)(g->today - b->planted) / crop_days(b->kind), 0, 1); }
int ready_to_harvest(Garden *g, Bed *b) { return b->active && growth(g, b) >= 1; }

/* event log */
uint32_t crc_step(uint32_t c, unsigned char v) { int i; c ^= v; for (i = 0; i < 8; i++) c = c & 1 ? (c >> 1) ^ 0xEDB88320u : c >> 1; return c; }
uint32_t crc_bytes(const void *data, size_t n) { const unsigned char *p = data; uint32_t c = 0xFFFFFFFFu; while (n--) c = crc_step(c, *p++); return ~c; }
uint32_t event_check(const Event *e) { int parts[3]; parts[0] = e->day; parts[1] = e->bed; parts[2] = (int)(e->liters * 100); return crc_bytes(parts, sizeof parts); }
int log_event(Garden *g, int bed, double liters) {
    Event *e;
    if (g->events >= MAX_LOG) { memmove(g->log, g->log + 1, (MAX_LOG - 1) * sizeof(Event)); g->events--; }
    e = &g->log[g->events++]; e->day = g->today; e->bed = bed; e->liters = liters; e->check = event_check(e); return g->events;
}
int verify_log(Garden *g) { int i, bad = 0; for (i = 0; i < g->events; i++) if (event_check(&g->log[i]) != g->log[i].check) bad++; return bad; }

/* watering */
double water_need(Garden *g, Bed *b) { double dry = clamp(0.7 - b->moisture, 0, 0.7); return (dry * 12 * b->area + evaporation(g->today, b->area)) * crop_factor(b->kind); }
double draw_tank(Garden *g, double liters) { double got = liters < g->tank ? liters : g->tank; g->tank -= got; return got; }
double water_bed(Garden *g, int i) {
    Bed *b = bed_at(g, i); double need, got;
    if (!b || !b->active || frost_risk(g->today)) return 0;
    need = water_need(g, b); got = draw_tank(g, need); b->moisture = clamp(b->moisture + got / (12 * b->area), 0, 1);
    log_event(g, i, got); return got;
}
double water_all(Garden *g) { double sum = 0; int i; for (i = 0; i < g->count; i++) sum += water_bed(g, i); return sum; }
void dry_out(Garden *g) { int i; for (i = 0; i < g->count; i++) { Bed *b = &g->beds[i]; b->moisture = clamp(b->moisture - evaporation(g->today, 1) * 0.05, 0, 1); } }
void next_day(Garden *g) { dry_out(g); g->today++; g->tank = clamp(g->tank + (season_of(g->today) == 3 ? 40 : 15), 0, 500); }

/* harvest and price */
double yield_of(Garden *g, Bed *b) { return b->area * 2.4 * growth(g, b) * (0.5 + b->moisture / 2) * crop_factor(b->kind); }
double unit_price(int kind, int season) { double p = 1.8 + kind * 0.65; return season == 3 ? p * 1.4 : p; }
double bulk_discount(double kg) { return kg > 100 ? 0.12 : kg > 40 ? 0.05 : 0; }
double sale_value(int kind, double kg, int day) { return kg * unit_price(kind, season_of(day)) * (1 - bulk_discount(kg)); }
double harvest_bed(Garden *g, int i) { Bed *b = bed_at(g, i); double kg; if (!b || !ready_to_harvest(g, b)) return 0; kg = yield_of(g, b); b->active = 0; return sale_value(b->kind, kg, g->today); }

/* two functions that call each other: a cycle in the call graph */
int plan_rest(Garden *g, int day, int depth);
int plan_work(Garden *g, int day, int depth) { if (depth <= 0) return 0; return frost_risk(day) ? plan_rest(g, day + 1, depth - 1) : 1 + plan_rest(g, day + 1, depth - 1); }
int plan_rest(Garden *g, int day, int depth) { if (depth <= 0) return 0; return season_of(day) == 3 ? plan_rest(g, day + 1, depth - 1) : plan_work(g, day + 1, depth - 1); }

/* reports */
void print_bar(double v) { int i, n = (int)(clamp(v, 0, 1) * 20); for (i = 0; i < 20; i++) putchar(i < n ? '#' : '.'); }
void print_bed(Garden *g, int i) { Bed *b = &g->beds[i]; printf("%-12s ", b->name); print_bar(b->moisture); printf(" %5.1f%% grown\n", growth(g, b) * 100); }
void print_garden(Garden *g) { int i; printf("Day %d, tank %.1f L, %s\n", g->today, g->tank, frost_risk(g->today) ? "frost warning" : "no frost"); for (i = 0; i < g->count; i++) print_bed(g, i); }
void print_log(Garden *g) { int i; for (i = 0; i < g->events; i++) printf("day %d bed %d %.2f L %08x\n", g->log[i].day, g->log[i].bed, g->log[i].liters, g->log[i].check); printf("%d damaged log entries\n", verify_log(g)); }

/* commands */
int command_add(Garden *g, const char *p) { char name[24], crop[24]; double area; int k; if (!read_word(&p, name, 24) || !read_word(&p, crop, 24) || !read_number(&p, &area)) return puts("usage: add NAME CROP AREA"); k = crop_kind(crop); if (k < 0) return puts("unknown crop"); return add_bed(g, name, k, area) < 0 ? puts("cannot add bed") : 0; }
int command_days(Garden *g, const char *p) { double n; if (!read_number(&p, &n)) n = 1; for (n = clamp(n, 1, 400); n >= 1; n--) next_day(g); return 0; }
int command_sell(Garden *g, const char *p) { char name[24]; double v; read_word(&p, name, 24); v = harvest_bed(g, find_bed(g, name)); return v > 0 ? printf("sold for %.2f\n", v) : puts("not ready"); }
int command_date(Garden *g, const char *p) { double y, m, d; if (!read_number(&p, &y) || !read_number(&p, &m) || !read_number(&p, &d) || m < 1 || m > 12) return puts("usage: date YEAR MONTH DAY"); g->today = day_number((int)y, (int)m, (int)d); return 0; }
int run_command(Garden *g, const char *line) {
    char word[16]; const char *p = line;
    if (!read_word(&p, word, 16)) return 0;
    if (same_text(word, "add")) return command_add(g, p);
    if (same_text(word, "water")) return printf("used %.2f L\n", water_all(g));
    if (same_text(word, "days")) return command_days(g, p);
    if (same_text(word, "sell")) return command_sell(g, p);
    if (same_text(word, "date")) return command_date(g, p);
    if (same_text(word, "plan")) return printf("%d working days\n", plan_work(g, g->today, 60));
    if (same_text(word, "log")) { print_log(g); return 0; }
    if (same_text(word, "show")) { print_garden(g); return 0; }
    return puts("unknown command");
}
int main(void) { static Garden g; char line[160]; g.tank = 200; g.today = 100; while (fgets(line, sizeof line, stdin)) run_command(&g, line); return 0; }
