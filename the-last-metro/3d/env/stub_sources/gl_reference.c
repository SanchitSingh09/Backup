typedef void* GLvoid;
void* glXGetProcAddress(const unsigned char* n){ return 0; }
void* glXGetProcAddressARB(const unsigned char* n){ return 0; }
GLvoid* glXChooseVisual(GLvoid* d,int s,int*a){ return 0; }
GLvoid* glXCreateContext(GLvoid* d,GLvoid* v,GLvoid* sh,int dir){ return 0; }
int glXMakeCurrent(GLvoid* d,unsigned long w,GLvoid* c){ return 1; }
void glXDestroyContext(GLvoid* d,GLvoid* c){}
void glXSwapBuffers(GLvoid* d,unsigned long w){}
int glXQueryVersion(GLvoid* d,int*a,int*b){ *a=1;*b=4; return 1; }
int glXQueryExtension(GLvoid* d,int*a,int*b){ *a=0;*b=0; return 1; }
int glXGetConfig(GLvoid* d,GLvoid* v,int a,int*b){ *b=0; return 0; }
int glXMakeContextCurrent(GLvoid* d,unsigned long a,unsigned long b,GLvoid*c){ return 1; }
const unsigned char* glGetString(unsigned int n){ return (const unsigned char*)"stub"; }
void glGetIntegerv(unsigned int p,int* v){ *v=0; }
void glGetFloatv(unsigned int p,float* v){ *v=0.0f; }
void glViewport(int x,int y,int w,int h){}
void glClear(unsigned int m){}
void glClearColor(float r,float g,float b,float a){}
void glEnable(unsigned int c){}
void glDisable(unsigned int c){}
void glFinish(void){}
void glFlush(void){}
void glReadPixels(int x,int y,int w,int h,unsigned int f,unsigned int t,GLvoid* p){}
void glPixelStorei(unsigned int p,int v){}
void glGetError(void){}
unsigned int glGetError_(void){ return 0; }

void* glXGetVisualFromFBConfig(void){ return 0; }

void* glXGetCurrentDisplay(void){ return 0; }

void* glXCreateWindow(void){ return 0; }

void* glXChooseFBConfig(void){ return 0; }

void* glXGetCurrentDrawable(void){ return 0; }

void* glXGetCurrentContext(void){ return 0; }

void* glXCreateNewContext(void){ return 0; }

void* glXQueryContext(void){ return 0; }
