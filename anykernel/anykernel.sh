### AnyKernel3 Ramdisk Mod Script
## Redline 4.14.357 for the Galaxy S10e (beyond0lte)

### AnyKernel setup
# global properties
properties() { '
kernel.string=Redline 4.14.357 - Made by Juniper
do.devicecheck=0
do.modules=0
do.systemless=0
do.cleanup=1
do.cleanuponabort=0
device.name1=beyond0lte
supported.versions=
supported.patchlevels=
supported.vendorpatchlevels=
'; } # end properties


### AnyKernel install
## boot shell variables
BLOCK=/dev/block/by-name/boot;
IS_SLOT_DEVICE=0;
RAMDISK_COMPRESSION=auto;

# import functions/variables and setup patching - see for reference (DO NOT REMOVE)
. tools/ak3-core.sh;

# boot install
dump_boot;
write_boot;
## end boot install
