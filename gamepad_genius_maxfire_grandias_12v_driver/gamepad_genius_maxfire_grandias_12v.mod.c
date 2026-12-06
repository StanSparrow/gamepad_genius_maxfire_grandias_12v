#include <linux/module.h>
#define INCLUDE_VERMAGIC
#include <linux/build-salt.h>
#include <linux/elfnote-lto.h>
#include <linux/export-internal.h>
#include <linux/vermagic.h>
#include <linux/compiler.h>

#ifdef CONFIG_UNWINDER_ORC
#include <asm/orc_header.h>
ORC_HEADER;
#endif

BUILD_SALT;
BUILD_LTO_INFO;

MODULE_INFO(vermagic, VERMAGIC_STRING);
MODULE_INFO(name, KBUILD_MODNAME);

__visible struct module __this_module
__section(".gnu.linkonce.this_module") = {
	.name = KBUILD_MODNAME,
	.init = init_module,
#ifdef CONFIG_MODULE_UNLOAD
	.exit = cleanup_module,
#endif
	.arch = MODULE_ARCH_INIT,
};

#ifdef CONFIG_MITIGATION_RETPOLINE
MODULE_INFO(retpoline, "Y");
#endif



static const struct modversion_info ____versions[]
__used __section("__versions") = {
	{ 0x300df4f0, "input_allocate_device" },
	{ 0xe859704b, "usb_alloc_urb" },
	{ 0x6fe8a202, "usb_free_urb" },
	{ 0x82152e65, "usb_alloc_coherent" },
	{ 0x656e4a6e, "snprintf" },
	{ 0xfa0bde56, "usb_register_driver" },
	{ 0x25e881f1, "input_unregister_device" },
	{ 0x37a0cba, "kfree" },
	{ 0xcbd4898c, "fortify_panic" },
	{ 0xbdfb6dbb, "__fentry__" },
	{ 0xbdec0437, "input_free_device" },
	{ 0x122c3a7e, "_printk" },
	{ 0x5757316d, "input_register_device" },
	{ 0xa916b694, "strnlen" },
	{ 0x3173741f, "usb_submit_urb" },
	{ 0x87a21cb3, "__ubsan_handle_out_of_bounds" },
	{ 0x513d1f8e, "usb_free_coherent" },
	{ 0x4c03a563, "random_kmalloc_seed" },
	{ 0xf61f6a42, "usb_deregister" },
	{ 0x5b8239ca, "__x86_return_thunk" },
	{ 0x885f04c3, "input_event" },
	{ 0xbf798a5d, "input_set_abs_params" },
	{ 0x1103880, "usb_kill_urb" },
	{ 0xd0e4bdda, "kmalloc_trace" },
	{ 0xf116693b, "kmalloc_caches" },
	{ 0x907364e, "module_layout" },
};

MODULE_INFO(depends, "");

MODULE_ALIAS("usb:v1A5Cp3033d*dc*dsc*dp*ic*isc*ip*in*");

MODULE_INFO(srcversion, "127B503EF8B9749D5F687F3");
