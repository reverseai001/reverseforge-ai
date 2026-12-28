// Reports of the new timesheet program. The weeks and csv reports do not exist in the original.
#include "entry.hpp"
#include <cstdlib>
#include <functional>
#include <iomanip>
#include <iostream>
#include <map>

namespace {
// Totals by a label, in order of first appearance.
class Totals {
public:
    void add(const std::string &label, int minutes) {
        if (index_.emplace(label, rows_.size()).second) rows_.emplace_back(label, 0);
        rows_[index_[label]].second += minutes;
    }
    const std::vector<std::pair<std::string, int>> &rows() const { return rows_; }

private:
    std::map<std::string, std::size_t> index_;
    std::vector<std::pair<std::string, int>> rows_;
};

int days(const Input &in, int rounding) {
    static const char kNames[] = "SunMonTueWedThuFriSat";
    Totals totals;
    for (const auto &e : in.entries) totals.add(std::string(kNames + 3 * e.date.weekday(), 3) + " " + e.date.text(), e.minutes(rounding));
    for (const auto &[label, sum] : totals.rows()) std::cout << label << ' ' << clock_text(sum) << (sum > 600 ? " long day\n" : "\n");
    return 0;
}

int projects(const Input &in, int rounding) {
    Totals totals;
    int all = 0;
    for (const auto &e : in.entries) {
        const int m = e.minutes(rounding);
        totals.add(e.project, m);
        all += m;
    }
    for (const auto &[name, sum] : totals.rows()) std::cout << std::left << std::setw(15) << name << ' ' << clock_text(sum) << ' ' << (all ? sum * 100 / all : 0) << "%\n";
    return 0;
}

int pay(const Input &in, int rounding) {
    int sum = 0;
    for (const auto &e : in.entries) sum += e.paid(rounding);
    std::cout << "paid time " << clock_text(sum) << '\n';
    return 0;
}

int check(const Input &in, int) {
    bool clean = true;
    for (std::size_t b = 0, n = in.entries.size(); b < n; ++b)
        for (std::size_t c = b + 1; c < n; ++c)
            if (in.entries[b].overlaps(in.entries[c])) {
                std::cout << "entries " << b + 1 << " and " << c + 1 << " overlap\n";
                clean = false;
            }
    if (clean) std::cout << "no overlaps\n";
    return clean ? 0 : 3;
}

int weeks(const Input &in, int rounding) {
    Totals totals;
    for (const auto &e : in.entries) totals.add(e.date.iso_week(), e.minutes(rounding));
    for (const auto &[label, sum] : totals.rows()) std::cout << label << ' ' << clock_text(sum) << '\n';
    return 0;
}

int csv(const Input &in, int rounding) {
    std::cout << "date,start,end,project,minutes\n";
    for (const auto &e : in.entries) {
        std::string name = e.project;
        if (name.find_first_of(",\"") != std::string::npos) {
            std::string quoted = "\"";
            for (char c : name) quoted += c == '"' ? std::string("\"\"") : std::string(1, c);
            name = quoted + "\"";
        }
        std::cout << e.date.text() << ',' << clock_text(e.from, true) << ',' << clock_text(e.until > kDay ? e.until - kDay : e.until, true) << ',' << name << ',' << e.minutes(rounding) << '\n';
    }
    return 0;
}
}  // namespace

int main(int argc, char **argv) {
    const std::map<std::string, std::function<int(const Input &, int)>> reports = {{"days", days}, {"projects", projects}, {"pay", pay}, {"check", check}, {"weeks", weeks}, {"csv", csv}};
    const auto chosen = argc == 2 || argc == 3 ? reports.find(argv[1]) : reports.end();
    const long rounding = argc == 3 ? std::strtol(argv[2], nullptr, 10) : 1;
    if (chosen == reports.end() || rounding < 1 || rounding > 60) {
        std::cerr << "usage: timesheet days|projects|pay|check [rounding minutes]\n";
        return 2;
    }
    const Input input = read_input(std::cin);
    const int code = chosen->second(input, static_cast<int>(rounding));
    std::cout.flush();
    if (input.skipped) std::cerr << input.skipped << " lines skipped\n";
    return code;
}
