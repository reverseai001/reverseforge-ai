// Original fixture for class layout tests.
#pragma once
#include <cstdint>
namespace rf {
struct Vec { float x, y, z; };
class Entity { public: virtual ~Entity(); virtual int tick(int) const; int id; protected: Vec pos; private: std::uint8_t flags : 3; std::uint8_t mode : 5; static int count; };
struct Tag { char t; };
union Payload { std::uint32_t whole; struct { std::uint16_t lo, hi; } half; std::uint8_t raw[8]; };
class Player final : public Entity, public Tag {
    union { int a; float b; };
    struct Inner { short s; Vec v; } inner;
    Payload payload[2];
    Entity* owner;
    int (*callback)(Player&, const char*);
    enum class Mode : std::uint8_t { Idle, Run = 7 } state;
public:
    int tick(int) const override;
    bool operator==(const Player&) const;
};
struct Root { int root; };
struct Left : virtual Root { int left; };
struct Diamond : Left, virtual Root { double d; };
struct Tail { int i; char c; Tail(); };
struct UsesTail : Tail { char c; short s; };
struct A1 { int same; };
struct A2 { long same; };
struct Ambiguous : A1, A2 { int z; };
struct __attribute__((packed)) Packed { char a; int b; short c; };
struct alignas(32) Wide { int a; alignas(16) char b; };
struct Bits { unsigned a : 3; unsigned b : 7; unsigned long c : 40; bool d : 1; unsigned char e; };
struct Pointers { Pointers* next; int grid[2][3]; const char* const names[2]; int& ref; int Pointers::*field; void (Pointers::*method)(); };
template <class T, int N> struct Box { T value[N]; int used; };
struct HasBox { Box<short, 5> box; char end; };
}
typedef struct { int first; struct { char second; } nested; } CStyle;
