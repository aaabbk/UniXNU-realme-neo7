// SPDX-License-Identifier: BSD-2-Clause-Patent
// Registers the software AES-CBC IOAESAccelerator provider (NativeAES27.cpp) on
// iOS 27 (24B156) so AppleImage4's matching on /defaults completes and IOKit goes
// quiet. Ported from the dting 24B156 implementation
// (drivers/DitingCrypto/DitingSoftwareAes27.cpp, configs/software-aes-24B156.json).
#include <IOKit/IOLib.h>
#include <IOKit/IOService.h>
#include <libkern/c++/OSMetaClass.h>
#include <libkern/OSKextLib.h>
#include <kern/thread.h>
#if DEVELOPMENT || DEBUG
#include <kern/realme_neo7_ramoops.h>
#endif
#include <mach/kmod.h>

extern "C" {
extern kmod_info_t g_kernel_kmod_info;
/* The compiler-generated static constructor; build-native-aes.py globalizes
 * this symbol and drops its __mod_init_func pointer, so the probe can run it
 * after the crypto family has started. */
void native_aes27_static_init(void) __asm__("__GLOBAL__sub_I_NativeAES27.cpp");
// 0 not run, 1 started (NativeAES registered), negative: last failed step.
volatile int native_aes_probe_state = 0;
volatile int native_aes_probe_attempts = 0;
}

namespace {

void fail(int step)
{
  native_aes_probe_state = -step;
  IOLog("NativeAES: not started (%d)\n", -step);
  thread_terminate(current_thread());
}

void worker(void *, wait_result_t)
{
#if DEVELOPMENT || DEBUG
  realme_neo7_ramoops_mark("Pw\n");
#endif
  /* The probe may run before IOKit matching has started the crypto family.
   * Wait for it in bounded steps; AppleImage4's start waits for the service. */
  OSReturn loaded = kOSReturnError;
  for (int attempt = 0; attempt < 1200; ++attempt) {
    native_aes_probe_attempts = attempt + 1;
    if (native_aes_probe_state == 1) {
      thread_terminate(current_thread());
    }
#if DEVELOPMENT || DEBUG
    if (attempt == 0) realme_neo7_ramoops_mark("PL+\n");
#endif
    loaded = OSKextLoadKextWithIdentifier("com.apple.iokit.IOCryptoAcceleratorFamily");
#if DEVELOPMENT || DEBUG
    if (attempt == 0) realme_neo7_ramoops_mark("PL-\n");
#endif
    if (loaded == kOSReturnSuccess || loaded == kOSKextReturnStartStopError) break;
#if DEVELOPMENT || DEBUG
    if (attempt == 0) realme_neo7_ramoops_mark("PS+\n");
#endif
    IOSleep(50);
#if DEVELOPMENT || DEBUG
    if (attempt == 0) realme_neo7_ramoops_mark("PS-\n");
#endif
  }
  if (loaded != kOSReturnSuccess && loaded != kOSKextReturnStartStopError) fail(1);
  void *handle = OSMetaClass::preModLoad(g_kernel_kmod_info.name);
  if (!handle) fail(2);
  native_aes27_static_init();
  if (OSMetaClass::postModLoad(handle)) fail(3);
  OSObject *object = OSMetaClass::allocClassWithName("NativeAES");
  IOService *aes = OSDynamicCast(IOService, object);
  IOService *parent = IOService::getResourceService();
  if (!aes || !parent || !aes->init()) { OSSafeReleaseNULL(object); fail(4); }
  if (!aes->attach(parent)) { aes->release(); fail(5); }
  if (!aes->start(parent)) { aes->detach(parent); aes->release(); fail(6); }
  aes->release();
  native_aes_probe_state = 1;
  IOLog("NativeAES: IOAESAccelerator registered (attempt %d)\n", native_aes_probe_attempts);
  thread_terminate(current_thread());
}

}  // namespace

extern "C" void realme_native_aes_probe(void)
{
#if DEVELOPMENT || DEBUG
  realme_neo7_ramoops_mark("P+\n");
#endif
  if (native_aes_probe_state == 1) {
#if DEVELOPMENT || DEBUG
    realme_neo7_ramoops_mark("P1\n");
#endif
    return;
  }
  /* The boot calls are serialized on the startup thread; -100 marks a live
   * worker so a second call cannot register a duplicate provider. */
  int expected = 0;
  if (!__sync_bool_compare_and_swap(&native_aes_probe_state, expected, -100)) {
#if DEVELOPMENT || DEBUG
    realme_neo7_ramoops_mark("P2\n");
#endif
    return;
  }
#if DEVELOPMENT || DEBUG
  realme_neo7_ramoops_mark("Pc\n");
#endif
  IOLog("NativeAES: probe start\n");
  thread_t thread = nullptr;
  if (kernel_thread_start(worker, nullptr, &thread) == KERN_SUCCESS) {
#if DEVELOPMENT || DEBUG
    realme_neo7_ramoops_mark("Pt\n");
#endif
    thread_deallocate(thread);
  } else {
#if DEVELOPMENT || DEBUG
    realme_neo7_ramoops_mark("Pe\n");
#endif
    native_aes_probe_state = -7;
  }
}
