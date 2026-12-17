// Verify a pbuffer on an Android 7 ARM device, including the ES3->ES2
// context retry used by GLContextEGL with the Nougat emulator translator.
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES2/gl2.h>
#include <stdio.h>
#include <string.h>

static int render(EGLDisplay display, int version) {
  const EGLint config_attrs[] = {EGL_SURFACE_TYPE, EGL_PBUFFER_BIT,
                                 EGL_RENDERABLE_TYPE,
                                 version == 3 ? EGL_OPENGL_ES3_BIT_KHR
                                              : EGL_OPENGL_ES2_BIT,
                                 EGL_NONE};
  EGLint count = 0;
  EGLConfig config;
  if (!eglChooseConfig(display, config_attrs, &config, 1, &count) || !count) {
    printf("No ES%d config\n", version);
    return 0;
  }

  const EGLint size[] = {EGL_WIDTH, 16, EGL_HEIGHT, 16, EGL_NONE};
  EGLSurface surface = eglCreatePbufferSurface(display, config, size);
  if (surface == EGL_NO_SURFACE) return 0;
  EGLint attrs[] = {EGL_CONTEXT_CLIENT_VERSION, version,
                    EGL_CONTEXT_MINOR_VERSION_KHR, 0, EGL_NONE};
  if (!strstr(eglQueryString(display, EGL_EXTENSIONS), "EGL_KHR_create_context"))
    attrs[2] = EGL_NONE;
  EGLContext ctx = eglCreateContext(display, config, EGL_NO_CONTEXT, attrs);
  if (ctx == EGL_NO_CONTEXT && attrs[2] != EGL_NONE) {
    EGLint error = eglGetError();
    if (error == EGL_BAD_ATTRIBUTE || error == EGL_BAD_CONFIG) {
      attrs[2] = EGL_NONE;
      for (int major = version; major >= 2; --major) {
        printf("EGL 0x%x, retrying ES%d without minor version\n", error, major);
        attrs[1] = major;
        ctx = eglCreateContext(display, config, EGL_NO_CONTEXT, attrs);
        if (ctx != EGL_NO_CONTEXT) break;
        error = eglGetError();
        if (error != EGL_BAD_CONFIG && error != EGL_BAD_MATCH) break;
      }
    }
  }
  int ok = 0;
  if (ctx != EGL_NO_CONTEXT && eglMakeCurrent(display, surface, surface, ctx)) {
    unsigned char rgba[4] = {0};
    glClearColor(0, 1, 0, 1);
    glClear(GL_COLOR_BUFFER_BIT);
    glReadPixels(0, 0, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, rgba);
    ok = glGetError() == GL_NO_ERROR && rgba[0] == 0 && rgba[1] == 255 &&
         rgba[2] == 0;
    printf("%s, pixel %u %u %u %u\n", glGetString(GL_VERSION), rgba[0], rgba[1],
           rgba[2], rgba[3]);
    eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
  }
  if (ctx != EGL_NO_CONTEXT) eglDestroyContext(display, ctx);
  eglDestroySurface(display, surface);
  return ok;
}

int main(void) {
  EGLDisplay display = eglGetDisplay(EGL_DEFAULT_DISPLAY);
  if (display == EGL_NO_DISPLAY || !eglInitialize(display, NULL, NULL)) return 2;
  int ok = render(display, 3) || render(display, 2);
  eglTerminate(display);
  puts(ok ? "PASS" : "FAIL");
  return ok ? 0 : 1;
}
