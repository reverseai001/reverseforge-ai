// Original fixture for PDB layouts. Covers what a PDB records less directly than DWARF.
#pragma once
namespace rf {
struct Vec { float x, y, z; };
class Entity { public: virtual ~Entity(); virtual int tick(int) const; int tick(float); static int count; int id; protected: Vec pos; private: unsigned char flags : 3; unsigned char mode : 5; };
struct Tag { char t; };
class Player final : public Entity, public Tag {
    union { int a; float b; struct { short lo, hi; }; };
    struct Inner { short s; Vec v; } inner;
    Entity* const owner = nullptr;
    int (*callback)(Player&, const char*, ...);
    enum class Mode : unsigned char { Idle, Run = 7 } state;
public:
    int tick(int) const override;
    long long wide; wchar_t name[8]; const volatile int* watched;
};
struct Mixed { int kind; union { struct { int x, y; union { char c; double d; }; } point; struct { char tag; long long big; }; char raw[24]; }; int end; };
union Value { struct { short lo, hi; }; int whole; unsigned char bytes[8]; };
struct Bits { unsigned a : 3; unsigned : 5; unsigned b : 7; unsigned char c : 2; unsigned long long d : 40; bool e : 1; };
#pragma pack(push, 1)
struct Tight { char a; int b; short c; };
#pragma pack(pop)
#pragma pack(push, 4)
struct Four { char a; double b; char c; long long d; int e; };
#pragma pack(pop)
struct alignas(32) Wide { int a; alignas(16) char b; };
struct HoldsWide { char c; Wide w; char d; };
struct alignas(16) Simd { virtual void go(); int n; };
struct Left { int left; virtual void l(); };
struct Right { double right; virtual void r(); };
struct Both : Left, Right { int own; void r() override; };
struct Root { int root; };
struct Virtual : virtual Root { int v; };
struct Pointers { Pointers* next; int grid[2][3]; const char* const names[2]; int Tag::*field; void (Entity::*method)(int); decltype(nullptr) none; };
enum Plain { Idle, Busy = -5 };
struct UsesPlain { Plain p; };
template <class T, int N> struct Box { T value[N]; T* cursor; int used; T get() const { return value[0]; } };
template <class T> struct Wrap : Box<T, 4> { Wrap* self; };
template <class K, class V> struct Pair { K key; V value; };
struct Uses { Box<short, 5> a; Box<Vec, 3> b; Wrap<float> w; Pair<const char*, Box<int, 2>> p; Box<unsigned __int64, 2> q; char end; };
}
