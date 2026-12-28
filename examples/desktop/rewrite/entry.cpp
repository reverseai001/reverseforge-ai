#include "entry.hpp"
#include <algorithm>
#include <cctype>
#include <cstdio>
#include <cstdlib>

namespace {
constexpr std::size_t kEntries = 200, kProjects = 20, kToken = 15, kLine = 199;

bool digits(const std::string &text, std::size_t at, std::size_t count, int &value) {
    value = 0;
    for (std::size_t i = at; i < at + count; ++i) {
        if (i >= text.size() || !std::isdigit(static_cast<unsigned char>(text[i]))) return false;
        value = value * 10 + (text[i] - '0');
    }
    return true;
}

// The civil calendar in years that begin in March, so the leap day comes last.
long serial_of(int year, int month, int day) {
    const long y = month > 2 ? year : year - 1;
    const long months = (month + 9) % 12;
    return 365 * y + y / 4 - y / 100 + y / 400 + (153 * months + 2) / 5 + day - 1 - 719468;
}

std::optional<int> clock_time(const std::string &text, std::size_t at) {
    int hour = 0, minute = 0;
    if (!digits(text, at, 2, hour) || text[at + 2] != ':' || !digits(text, at + 3, 2, minute)) return std::nullopt;
    const int total = hour * 60 + minute;
    if (minute > 59 || total > kDay) return std::nullopt;
    return total;
}

// The next word, cut at the limit. The rest of a longer word stays for the next call.
std::string word(const std::string &line, std::size_t &at) {
    while (at < line.size() && std::isspace(static_cast<unsigned char>(line[at]))) ++at;
    const std::size_t begin = at;
    while (at < line.size() && at - begin < kToken && !std::isspace(static_cast<unsigned char>(line[at]))) ++at;
    return line.substr(begin, at - begin);
}

std::optional<Entry> parse(const std::string &line) {
    std::size_t at = 0;
    const std::string date = word(line, at), span = word(line, at), project = word(line, at);
    const auto day = Date::parse(date);
    if (project.empty() || !day || span.size() != 11 || span[5] != '-') return std::nullopt;
    const auto from = clock_time(span, 0), until = clock_time(span, 6);
    const long pause = std::strtol(line.c_str() + at, nullptr, 10);
    if (!from || !until || pause < 0) return std::nullopt;
    Entry e;
    e.date = *day;
    e.from = *from;
    e.until = *until < *from ? *until + kDay : *until;
    e.entered_break = static_cast<int>(std::min(pause, 100000L));
    e.project = project;
    return e;
}
}  // namespace

std::optional<Date> Date::parse(const std::string &text) {
    int year = 0, month = 0, day = 0;
    if (text.size() != 10 || !digits(text, 0, 4, year) || text[4] != '-' || !digits(text, 5, 2, month) || text[7] != '-' || !digits(text, 8, 2, day)) return std::nullopt;
    if (year < 1970 || month < 1 || month > 12 || day < 1) return std::nullopt;
    Date d{serial_of(year, month, day)};
    int y = 0, m = 0, back = 0;
    d.split(y, m, back);  // a day that does not exist lands in the next month
    if (m != month) return std::nullopt;
    return d;
}

void Date::split(int &year, int &month, int &day) const {
    year = 1970 + static_cast<int>(serial / 366);
    while (serial_of(year + 1, 1, 1) <= serial) ++year;
    month = 1;
    while (month < 12 && serial_of(year, month + 1, 1) <= serial) ++month;
    day = static_cast<int>(serial - serial_of(year, month, 1)) + 1;
}

std::string Date::text() const {
    int y = 0, m = 0, d = 0;
    split(y, m, d);
    char out[40];
    std::snprintf(out, sizeof out, "%04d-%02d-%02d", y, m, d);
    return out;
}

std::string Date::iso_week() const {
    // A week belongs to the year that holds its Thursday.
    const Date thursday{serial - (weekday() + 6) % 7 + 3};
    int y = 0, m = 0, d = 0;
    thursday.split(y, m, d);
    char out[40];
    std::snprintf(out, sizeof out, "%04d-W%02d", y, static_cast<int>((thursday.serial - serial_of(y, 1, 1)) / 7) + 1);
    return out;
}

int Entry::minutes(int rounding) const {
    const int span = until - from;
    const int legal = span > 540 ? 45 : span > 360 ? 30 : 0;
    const int net = std::max(0, span - std::max(legal, entered_break));
    return rounding > 1 ? (net + rounding / 2) / rounding * rounding : net;
}

int Entry::paid(int rounding) const {
    const int day = date.weekday();
    const int percent = day == 0 ? 150 : day == 6 ? 125 : 100;
    // Night runs from 22:00 to 06:00. An entry can touch the one before, during and after its first day.
    int night = 0;
    for (int start = -120; start < 2 * kDay; start += kDay) night += std::max(0, std::min(until, start + 480) - std::max(from, start));
    return minutes(rounding) * percent / 100 + night / 4;
}

bool Entry::overlaps(const Entry &other) const { return date.serial == other.date.serial && from < other.until && other.from < until; }

Input read_input(std::istream &in) {
    Input result;
    std::string whole;
    while (std::getline(in, whole)) {
        // Very long lines are read in pieces of 199 characters.
        std::size_t begin = 0;
        const std::string line = whole + (in.eof() ? "" : "\n");
        do {
            const std::string piece = line.substr(begin, kLine);
            begin += kLine;
            if (piece.empty() || piece[0] == '#' || piece[0] == '\n' || piece[0] == '\r') continue;
            const auto e = parse(piece);
            auto &names = result.projects;
            const bool known = e && std::find(names.begin(), names.end(), e->project) != names.end();
            if (!e || result.entries.size() >= kEntries || (!known && names.size() >= kProjects)) {
                ++result.skipped;
                continue;
            }
            if (!known) names.push_back(e->project);
            result.entries.push_back(*e);
        } while (begin < line.size());
    }
    return result;
}

std::string clock_text(int minutes, bool two_digit_hours) {
    char out[40];
    std::snprintf(out, sizeof out, two_digit_hours ? "%02d:%02d" : "%d:%02d", minutes / 60, minutes % 60);
    return out;
}
