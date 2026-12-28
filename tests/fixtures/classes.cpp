#include "classes.hpp"
namespace rf {
Entity::~Entity() {}
int Entity::tick(int n) const { return n; }
int Player::tick(int n) const { return n + 1; }
bool Player::operator==(const Player& o) const { return this == &o; }
Tail::Tail() {}
int number;
Player player; Diamond diamond; UsesTail tail; Ambiguous ambiguous; Packed packed; Wide wide; Bits bits; HasBox box; Box<short, 5> plain;
Pointers pointers{nullptr, {}, {}, number, nullptr, nullptr};
}
CStyle cstyle;
