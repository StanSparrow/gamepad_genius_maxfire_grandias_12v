obj-m += gamepad_genius_maxfire_grandias_12v.o
gamepad_genius_maxfire_grandias_12v-objs := main.o

all:
	make -C /lib/modules/$(shell uname -r)/build M=$(PWD) modules
	/usr/src/linux-headers-$(shell uname -r)/scripts/sign-file sha256 /home/stan/mok/MOK.priv /home/stan/mok/MOK.der gamepad_genius_maxfire_grandias_12v.ko

clean:
	make -C /lib/modules/$(shell uname -r)/build M=$(PWD) clean
