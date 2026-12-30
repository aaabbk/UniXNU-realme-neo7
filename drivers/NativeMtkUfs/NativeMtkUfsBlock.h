#pragma once

#include <IOKit/storage/IOBlockStorageDevice.h>

class NativeMtkUfs;

// The QEMU OS window is a separate nub. Its metaclass is constructed in the
// same deferred translation unit as the storage bridge, after IOStorageFamily.
class NativeMtkUfsBlock : public IOBlockStorageDevice {
  OSDeclareDefaultStructors(NativeMtkUfsBlock)

  NativeMtkUfs *transport() const;

public:
  IOReturn doEjectMedia() override { return kIOReturnUnsupported; }
  IOReturn doFormatMedia(UInt64) override { return kIOReturnNotWritable; }
  UInt32 doGetFormatCapacities(UInt64 *, UInt32) const override { return 0; }
  char *getVendorString() override { return const_cast<char *>("MediaTek"); }
  char *getProductString() override { return const_cast<char *>("UFS LU2 read-only"); }
  char *getRevisionString() override { return const_cast<char *>("1.0"); }
  char *getAdditionalDeviceInfoString() override {
    return const_cast<char *>("MT6989 UFS, polled UIC/UTP");
  }
  IOReturn reportBlockSize(UInt64 *) override;
  IOReturn reportMaxValidBlock(UInt64 *) override;
  IOReturn reportMediaState(bool *, bool *) override;
  IOReturn reportEjectability(bool *value) override {
    *value = false;
    return kIOReturnSuccess;
  }
  IOReturn reportRemovability(bool *value) override {
    *value = false;
    return kIOReturnSuccess;
  }
  IOReturn reportWriteProtection(bool *value) override {
    *value = true;
    return kIOReturnSuccess;
  }
  IOReturn doSynchronizeCache() override;
  IOReturn doSynchronize(UInt64, UInt64, IOStorageSynchronizeOptions) override {
    return doSynchronizeCache();
  }
  IOReturn getWriteCacheState(bool *value) override {
    *value = false;
    return kIOReturnSuccess;
  }
  IOReturn setWriteCacheState(bool) override { return kIOReturnUnsupported; }
  IOReturn doAsyncReadWrite(IOMemoryDescriptor *, UInt64, UInt64,
                            IOStorageAttributes *, IOStorageCompletion *) override;
};
