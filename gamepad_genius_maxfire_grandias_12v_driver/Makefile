obj-m += gamepad_genius_maxfire_grandias_12v.o
gamepad_genius_maxfire_grandias_12v-objs := main.o

KVER ?= $(shell uname -r)
KDIR ?= /lib/modules/$(KVER)/build
PWD := $(shell pwd)

MOK_PRIV ?= /home/stan/mok/MOK.priv
MOK_DER  ?= /home/stan/mok/MOK.der
SIGN_TOOL := /usr/src/linux-headers-$(KVER)/scripts/sign-file

ifeq ($(BUILD),debug)
    ccflags-y += -g -O0 -DDEBUG
else
    ccflags-y += -O2
endif

all: release

release:
	$(MAKE) -C $(KDIR) M=$(PWD) BUILD=release modules
	$(SIGN_TOOL) sha256 $(MOK_PRIV) $(MOK_DER) gamepad_genius_maxfire_grandias_12v.ko

debug:
	$(MAKE) -C $(KDIR) M=$(PWD) BUILD=debug modules
	$(SIGN_TOOL) sha256 $(MOK_PRIV) $(MOK_DER) gamepad_genius_maxfire_grandias_12v.ko

load:
	-sudo rmmod gamepad_genius_maxfire_grandias_12v
	sudo insmod gamepad_genius_maxfire_grandias_12v.ko
	sudo chmod 0666 /dev/input/event* /dev/genius_ctl

clean:
	$(MAKE) -C $(KDIR) M=$(PWD) clean
