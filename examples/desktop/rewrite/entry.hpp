// Entries and working-time rules of the new timesheet program.
#pragma once
#include <istream>
#include <optional>
#include <string>
#include <vector>

constexpr int kDay = 24 * 60;

// Days since 1970-01-01, so that dates compare and give weekdays without tables.
struct Date {
    long serial = 0;
    static std::optional<Date> parse(const std::string &text);
    int weekday() const { return static_cast<int>((serial + 4) % 7); }  // 0 is Sunday
    void split(int &year, int &month, int &day) const;
    std::string text() const;
    std::string iso_week() const;
};

struct Entry {
    Date date;
    int from = 0, until = 0;  // until can pass midnight
    int entered_break = 0;
    std::string project;
    int minutes(int rounding) const;
    int paid(int rounding) const;
    bool overlaps(const Entry &other) const;
};

struct Input {
    std::vector<Entry> entries;
    std::vector<std::string> projects;  // in order of first appearance
    int skipped = 0;
};

Input read_input(std::istream &in);
std::string clock_text(int minutes, bool two_digit_hours = false);
