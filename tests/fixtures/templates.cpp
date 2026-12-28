#include <cstdint>
namespace rf {
struct Vec { float x,y,z; };
template <class T,int N> struct Box { T value[N]; T* cursor; int used; const T& at(int) const; virtual void set(T,int); void (*hook)(T,const Box<T,N>*); };
template <class T,int N> void Box<T,N>::set(T,int){}
template <class T> struct Wrap : Box<T,4> { T* next; Wrap<T>* self; };
template <class K,class V> class Table { struct Slot { K key; V value; Slot* next; }; enum class State : char { Free, Used }; Slot slots[8]; State states[8]; union { K last; std::uint32_t raw; }; public: int count; };
template <class T,int N> struct Odd { T edge[N+1]; char twice[N*2]; unsigned bits : N; Box<T,N> inner; };
template <class T> struct Special { T a; };
template <> struct Special<char> { int other; char b; };
template <bool B> struct Cond { int x; };
template <class T> struct Fn { using type=T; type v; };
Box<short,5> a; Box<Vec,3> b; Box<int*,2> bb; Wrap<float> w; Wrap<Vec> w2; Table<int,Vec> t1; Table<short,double> t2; Odd<char,3> o1; Odd<long,6> o2;
Special<int> s1; Special<long> s2; Special<char> s3; Cond<true> c1; Cond<false> c2; Fn<int(*)(char)> f1; Fn<int[3]> f2; Fn<const char*> f3;
}
