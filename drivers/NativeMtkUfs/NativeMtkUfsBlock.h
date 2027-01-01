#pragma once

#include <IOKit/storage/IOBlockStorageDevice.h>

class NativeMtkUfs;

// Each QEMU APFS window gets a nub. Its metaclass is constructed in the
// same deferred translation unit as the storage bridge, after IOStorageFamily.
class NativeMtkUfsBlock : public IOBlockStorageDevice {
  OSDeclareDefaultStructors(NativeMtkUfsBlock)
  friend class NativeMtkUfs;

private:
  // A metaclass-allocated default instance has no usable window. Only the
  // transport constructs populated nubs, before attach or matching can run.
  enum class Role { OS, SystemOS };
  const Role role = Role::OS;
  const UInt64 baseLba = 0;
  const UInt64 blockCount = 0;
  NativeMtkUfsBlock(Role, UInt64, UInt64);
  const char *windowName() const { return role == Role::OS ? "OS" : "SystemOS"; }
  NativeMtkUfs *transport() const;

public:
  IOReturn doEjectMedia() override { return kIOReturnUnsupported; }
  IOReturn doFormatMedia(UInt64) override { return kIOReturnNotWritable; }
  UInt32 doGetFormatCapacities(UInt64 *, UInt32) const override { return 0; }
  char *getVendorString() override { return const_cast<char *>("MediaTek"); }
  char *getProductString() override {
    return const_cast<char *>(role == Role::OS ? "UFS LU2 read-only" : "UFS SystemOS read-only");
  }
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
