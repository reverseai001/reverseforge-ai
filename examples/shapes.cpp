// Classes of the tests: one base, several bases, a virtual base, an abstract class, and one that hides its base.
// With -DFREE it needs no library, so clang and lld-link can make a Windows program with the class format of Microsoft.
#ifdef FREE
extern "C" int _purecall(){return 0;}
void operator delete(void*,decltype(sizeof 0)) noexcept {}
void operator delete(void*) noexcept {}
static char heap[4096];static int used;void*operator new(decltype(sizeof 0) n){void*p=heap+used;used+=(n+15)&~15;return p;}
extern "C" int _fltused=0;
#endif
namespace shapes{
struct Shape{int id=1;virtual ~Shape(){} virtual int area()const=0;virtual int sides()const{return 0;}};
struct Named{const char*name="n";virtual ~Named(){} virtual int length()const{return name[0];}};
struct Box:Shape{int w=2,h=3;int area()const override{return w*h;} int sides()const override{return 4;} virtual int depth()const{return 1;}};
struct Label:Box,Named{int size=5;int length()const override{return size*7;} int area()const override{return w*h+size;}};
struct Root{int r=9;virtual ~Root(){} virtual int root()const{return r;}};
struct Left:virtual Root{int l=8;virtual int left()const{return l+r;}};
struct Hidden:private Shape{int area()const override{return 77;} int twice()const{return area()*2;}};
}
using namespace shapes;
__attribute__((noinline)) int total(const Shape&s){return s.area()*10+s.sides();}
__attribute__((noinline)) int text(const Named&n){return n.length();}
__attribute__((noinline)) int deep(const Box&b){return b.depth();}
__attribute__((noinline)) int root(const Root&b){return b.root();}
int main(int c,char**){Box*b=c>5?new Label:new Box;Label*l=new Label;Left*f=new Left;Hidden*h=new Hidden;int r=total(*b)+text(*l)+deep(*l)+root(*f)+f->left()+h->twice();delete b;return r;}
#ifdef FREE
extern "C" int entry(){return main(1,nullptr);}
#endif
