#include <linux/module.h>
#include <linux/kernel.h>
#include <linux/usb.h>
#include <linux/slab.h>
#include <linux/usb/input.h>
#include <linux/input.h>
#include <linux/miscdevice.h>
#include <linux/fs.h>
#include <linux/uaccess.h>
#include <linux/spinlock.h>

#define VENDOR_ID  0x1a5c
#define PRODUCT_ID 0x3033

#define NUM_CONTROLS 24
#define MAX_COMBO    4

#define ACT_NONE         0
#define ACT_CURSOR_UP    0x1001
#define ACT_CURSOR_DOWN  0x1002
#define ACT_CURSOR_LEFT  0x1003
#define ACT_CURSOR_RIGHT 0x1004
#define ACT_WHEEL_UP     0x1005
#define ACT_WHEEL_DOWN   0x1006
#define ACT_WHEEL_LEFT   0x1007
#define ACT_WHEEL_RIGHT  0x1008
#define ACT_TOGGLE_OSK   0x1009

enum {
    CTRL_BTN_0 = 0, CTRL_BTN_1, CTRL_BTN_2, CTRL_BTN_3,
    CTRL_BTN_4, CTRL_BTN_5, CTRL_BTN_6, CTRL_BTN_7,
    CTRL_BTN_8, CTRL_BTN_9, CTRL_BTN_10, CTRL_BTN_11,
    CTRL_HAT_UP, CTRL_HAT_DOWN, CTRL_HAT_LEFT, CTRL_HAT_RIGHT,
    CTRL_LSTICK_UP, CTRL_LSTICK_DOWN, CTRL_LSTICK_LEFT, CTRL_LSTICK_RIGHT,
    CTRL_RSTICK_UP, CTRL_RSTICK_DOWN, CTRL_RSTICK_LEFT, CTRL_RSTICK_RIGHT
};

struct genius_keymap_blob {
    __u16 actions[NUM_CONTROLS][MAX_COMBO];
	__u8 cursor_speed;
} __packed;

struct genius_dev {
    struct usb_device *udev;
    struct urb *irq_urb;
    unsigned char *data;
    dma_addr_t data_dma;
	struct input_dev *idev;
	struct input_dev *v_kbm;
	char phys[64];
	char phys_kbm[64];

    spinlock_t lock;
    struct genius_keymap_blob keymap;
    bool prev_active[NUM_CONTROLS];
    unsigned int scroll_tick;
};

static struct genius_dev *g_dev;
static DEFINE_MUTEX(g_dev_mutex);

static const struct { int x, y; } hat_to_axis[16] = {
    [0] = { 0, 0 }, [1] = { 0, -1 }, [2] = { 1, -1 }, [3] = { 1, 0 },
    [4] = { 1, 1 }, [5] = { 0, 1 },  [6] = { -1, 1 }, [7] = { -1, 0 }, [8] = { -1, -1 }
};

static const unsigned short genius_btn_map[12] = {
    BTN_TRIGGER, BTN_THUMB, BTN_THUMB2, BTN_TOP,
    BTN_TOP2, BTN_PINKIE, BTN_BASE, BTN_BASE2,
    BTN_BASE3, BTN_BASE4, BTN_BASE5, BTN_BASE6
};

static void genius_set_default_keymap(struct genius_keymap_blob *km)
{
    memset(km, 0, sizeof(*km));
    km->actions[CTRL_LSTICK_UP][0]    = ACT_CURSOR_UP;
    km->actions[CTRL_LSTICK_DOWN][0]  = ACT_CURSOR_DOWN;
    km->actions[CTRL_LSTICK_LEFT][0]  = ACT_CURSOR_LEFT;
    km->actions[CTRL_LSTICK_RIGHT][0] = ACT_CURSOR_RIGHT;
    km->actions[CTRL_RSTICK_UP][0]    = ACT_WHEEL_UP;
    km->actions[CTRL_RSTICK_DOWN][0]  = ACT_WHEEL_DOWN;
    km->actions[CTRL_RSTICK_LEFT][0]  = ACT_WHEEL_LEFT;
    km->actions[CTRL_RSTICK_RIGHT][0] = ACT_WHEEL_RIGHT;
    km->actions[CTRL_BTN_0][0]        = BTN_LEFT;
    km->actions[CTRL_BTN_1][0]        = BTN_RIGHT;
    km->actions[CTRL_BTN_4][0]        = KEY_VOLUMEDOWN;
    km->actions[CTRL_BTN_5][0]        = KEY_VOLUMEUP;
	km->cursor_speed = 4;
}

static void genius_release_all_virtual(struct genius_dev *dev)
{
    int c, k;
    for (c = 0; c < NUM_CONTROLS; c++) {
        if (dev->prev_active[c]) {
            for (k = 0; k < MAX_COMBO; k++) {
                u16 code = dev->keymap.actions[c][k];
                if (code > 0 && code < 0x1000)
                    input_report_key(dev->v_kbm, code, 0);
                else if (code == ACT_TOGGLE_OSK)
                    input_report_key(dev->v_kbm, KEY_F24, 0);
            }
            dev->prev_active[c] = false;
        }
    }
    input_sync(dev->v_kbm);
}

static ssize_t genius_ctl_write(struct file *file, const char __user *buf,
                                size_t count, loff_t *ppos)
{
    struct genius_keymap_blob tmp;
    unsigned long flags;

    if (count != sizeof(struct genius_keymap_blob))
        return -EINVAL;

    if (copy_from_user(&tmp, buf, sizeof(tmp)))
        return -EFAULT;

    mutex_lock(&g_dev_mutex);
    if (g_dev) {
        spin_lock_irqsave(&g_dev->lock, flags);
        genius_release_all_virtual(g_dev);
        memcpy(&g_dev->keymap, &tmp, sizeof(tmp));
        spin_unlock_irqrestore(&g_dev->lock, flags);
    }
    mutex_unlock(&g_dev_mutex);

    return count;
}

static const struct file_operations genius_ctl_fops = {
    .owner = THIS_MODULE,
    .write = genius_ctl_write,
};

static struct miscdevice genius_ctl_misc = {
    .minor = MISC_DYNAMIC_MINOR,
    .name  = "genius_ctl",
    .fops  = &genius_ctl_fops,
    .mode  = 0666,
};

/* Эта функция вызывается каждый раз, когда геймпад присылает данные */
static void genius_irq(struct urb *urb)
{
    struct genius_dev *dev = urb->context;
    int status;

    if (urb->status) {
        if (urb->status == -ENOENT || urb->status == -ECONNRESET || urb->status == -ESHUTDOWN)
            return;
        pr_err("gamepad_genius_maxfire_grandias_12v (Honey Bee): error URB: %d\n", urb->status);
        goto resubmit;
    }

    unsigned char *d = dev->data;
    int i, k, hat = d[4] & 0x0f;
    bool cur_discrete[NUM_CONTROLS] = { false };
    int cur_factor[NUM_CONTROLS] = { 0 };
    int move_x = 0, move_y = 0, wheel_v = 0, wheel_h = 0;
    bool kbm_syn = false;
    unsigned long flags;

    input_report_abs(dev->idev, ABS_X,  d[0]);
    input_report_abs(dev->idev, ABS_Y,  d[1]);
    input_report_abs(dev->idev, ABS_Z,  d[2]);
    input_report_abs(dev->idev, ABS_RZ, d[3]);

    input_report_abs(dev->idev, ABS_HAT0X, hat_to_axis[hat].x);
    input_report_abs(dev->idev, ABS_HAT0Y, hat_to_axis[hat].y);

    for (i = 0; i < 4; i++) {
        bool pressed = (d[4] >> (i + 4)) & 1;
        input_report_key(dev->idev, genius_btn_map[i], pressed);
        cur_discrete[CTRL_BTN_0 + i] = pressed;
        if (pressed)
            cur_factor[CTRL_BTN_0 + i] = 100;
    }
    for (i = 0; i < 8; i++) {
        bool pressed = (d[5] >> i) & 1;
        input_report_key(dev->idev, genius_btn_map[i + 4], pressed);
        cur_discrete[CTRL_BTN_4 + i] = pressed;
        if (pressed)
            cur_factor[CTRL_BTN_4 + i] = 100;
    }

    input_sync(dev->idev);

    if (hat_to_axis[hat].y == -1) { cur_discrete[CTRL_HAT_UP] = true;    cur_factor[CTRL_HAT_UP] = 100; }
    if (hat_to_axis[hat].y ==  1) { cur_discrete[CTRL_HAT_DOWN] = true;  cur_factor[CTRL_HAT_DOWN] = 100; }
    if (hat_to_axis[hat].x == -1) { cur_discrete[CTRL_HAT_LEFT] = true;  cur_factor[CTRL_HAT_LEFT] = 100; }
    if (hat_to_axis[hat].x ==  1) { cur_discrete[CTRL_HAT_RIGHT] = true; cur_factor[CTRL_HAT_RIGHT] = 100; }

    {
        struct { int neg_idx, pos_idx, delta; } axes[4] = {
            { CTRL_LSTICK_LEFT, CTRL_LSTICK_RIGHT, (int)d[0] - 128 },
            { CTRL_LSTICK_UP,   CTRL_LSTICK_DOWN,  (int)d[1] - 128 },
            { CTRL_RSTICK_UP,   CTRL_RSTICK_DOWN,  (int)d[2] - 128 },
            { CTRL_RSTICK_LEFT, CTRL_RSTICK_RIGHT, (int)d[3] - 128 },
        };
        for (i = 0; i < 4; i++) {
            int delta = axes[i].delta;
            if (delta < -35) cur_discrete[axes[i].neg_idx] = true;
            if (delta >  35) cur_discrete[axes[i].pos_idx] = true;

            if (delta < -14) {
                int f = (-delta * 100) / 64;
                cur_factor[axes[i].neg_idx] = f > 150 ? 150 : f;
            } else if (delta > 14) {
                int f = (delta * 100) / 64;
                cur_factor[axes[i].pos_idx] = f > 150 ? 150 : f;
            }
        }
    }

    spin_lock_irqsave(&dev->lock, flags);

    for (i = 0; i < NUM_CONTROLS; i++) {
        if (cur_discrete[i] != dev->prev_active[i]) {
            int state = cur_discrete[i] ? 1 : 0;
            dev->prev_active[i] = cur_discrete[i];
            for (k = 0; k < MAX_COMBO; k++) {
                u16 code = dev->keymap.actions[i][k];
                if (code > 0 && code < 0x1000) {
                    input_report_key(dev->v_kbm, code, state);
                    kbm_syn = true;
                } else if (code == ACT_TOGGLE_OSK) {
                    input_report_key(dev->v_kbm, KEY_F24, state);
                    kbm_syn = true;
                }
            }
        }

        if (cur_factor[i] > 0) {
            int base_speed = dev->keymap.cursor_speed ? dev->keymap.cursor_speed : 4;
			int speed = (base_speed * cur_factor[i]) / 100;
			if (speed < 1)
				speed = 1;

            for (k = 0; k < MAX_COMBO; k++) {
                switch (dev->keymap.actions[i][k]) {
                case ACT_CURSOR_LEFT:  move_x -= speed; break;
                case ACT_CURSOR_RIGHT: move_x += speed; break;
                case ACT_CURSOR_UP:    move_y -= speed; break;
                case ACT_CURSOR_DOWN:  move_y += speed; break;
                case ACT_WHEEL_UP:     wheel_v = 1;     break;
                case ACT_WHEEL_DOWN:   wheel_v = -1;    break;
                case ACT_WHEEL_LEFT:   wheel_h = -1;    break;
                case ACT_WHEEL_RIGHT:  wheel_h = 1;     break;
                }
            }
        }
    }

    if (move_x != 0 || move_y != 0) {
        input_report_rel(dev->v_kbm, REL_X, move_x);
        input_report_rel(dev->v_kbm, REL_Y, move_y);
        kbm_syn = true;
    }

    if (wheel_v != 0 || wheel_h != 0) {
        dev->scroll_tick++;
        if (dev->scroll_tick % 6 == 0) {
            if (wheel_v != 0)
                input_report_rel(dev->v_kbm, REL_WHEEL, wheel_v);
            if (wheel_h != 0)
                input_report_rel(dev->v_kbm, REL_HWHEEL, wheel_h);
            kbm_syn = true;
        }
    } else {
        dev->scroll_tick = 0;
    }

    if (kbm_syn)
        input_sync(dev->v_kbm);

    spin_unlock_irqrestore(&dev->lock, flags);

resubmit:
    /* Перезапускаем ожидание следующего пакета от геймпада */
    status = usb_submit_urb(urb, GFP_ATOMIC);
    if (status)
        pr_err("gamepad_genius_maxfire_grandias_12v (Honey Bee): cannot restart URB: %d\n", status);
}

/* Вызывается при подключении геймпада */
static int genius_probe(struct usb_interface *interface, const struct usb_device_id *id)
{
    struct usb_device *udev = interface_to_usbdev(interface);
    struct usb_host_interface *iface_desc = interface->cur_altsetting;
    struct usb_endpoint_descriptor *endpoint = NULL;
    struct genius_dev *dev;
    int i, pipe, maxp;
	struct input_dev *input_dev;

    /* Ищем Interrupt IN endpoint (канал, по которому геймпад шлёт нажатия) */
    for (i = 0; i < iface_desc->desc.bNumEndpoints; i++) {
        struct usb_endpoint_descriptor *ep = &iface_desc->endpoint[i].desc;
        if (usb_endpoint_is_int_in(ep)) {
            endpoint = ep;
            break;
        }
    }

    if (!endpoint) {
        pr_err("gamepad_genius_maxfire_grandias_12v (Honey Bee): Interrupt IN endpoint not found\n");
        return -ENODEV;
    }

    dev = kzalloc(sizeof(*dev), GFP_KERNEL);
    if (!dev)
        return -ENOMEM;

    spin_lock_init(&dev->lock);
    genius_set_default_keymap(&dev->keymap);

    dev->udev = udev;
    pipe = usb_rcvintpipe(udev, endpoint->bEndpointAddress);
    maxp = usb_maxpacket(udev, pipe);

    /* Выделяем DMA-безопасный буфер и URB */
    dev->data = usb_alloc_coherent(udev, maxp, GFP_KERNEL, &dev->data_dma);
    if (!dev->data)
        goto err_free_dev;

    dev->irq_urb = usb_alloc_urb(0, GFP_KERNEL);
    if (!dev->irq_urb)
        goto err_free_buf;

    usb_fill_int_urb(dev->irq_urb, udev, pipe, dev->data, maxp,
                     genius_irq, dev, endpoint->bInterval);
    dev->irq_urb->transfer_dma = dev->data_dma;
    dev->irq_urb->transfer_flags |= URB_NO_TRANSFER_DMA_MAP;

    usb_set_intfdata(interface, dev);

	input_dev = input_allocate_device();
    if (!input_dev)
        goto err_free_urb;

    dev->idev = input_dev;
    usb_make_path(udev, dev->phys, sizeof(dev->phys));
    strlcat(dev->phys, "/input0", sizeof(dev->phys));

    input_dev->name = "Genius MaxFire Grandias 12V";
    input_dev->phys = dev->phys;
    usb_to_input_id(udev, &input_dev->id);
    input_dev->dev.parent = &interface->dev;

    __set_bit(EV_KEY, input_dev->evbit);
    __set_bit(EV_ABS, input_dev->evbit);
    for (i = 0; i < 12; i++)
        __set_bit(genius_btn_map[i], input_dev->keybit);

    input_set_abs_params(input_dev, ABS_X,  0, 255, 4, 8);
    input_set_abs_params(input_dev, ABS_Y,  0, 255, 4, 8);
    input_set_abs_params(input_dev, ABS_Z,  0, 255, 4, 8);
    input_set_abs_params(input_dev, ABS_RZ, 0, 255, 4, 8);
    input_set_abs_params(input_dev, ABS_HAT0X, -1, 1, 0, 0);
    input_set_abs_params(input_dev, ABS_HAT0Y, -1, 1, 0, 0);

    if (input_register_device(dev->idev)) {
        input_free_device(input_dev);
        goto err_free_urb;
    }

    dev->v_kbm = input_allocate_device();
    if (!dev->v_kbm)
        goto err_unreg_idev;

    usb_make_path(udev, dev->phys_kbm, sizeof(dev->phys_kbm));
    strlcat(dev->phys_kbm, "/input1", sizeof(dev->phys_kbm));

    dev->v_kbm->name = "Genius MaxFire Virtual KBM";
    dev->v_kbm->phys = dev->phys_kbm;
    dev->v_kbm->id.bustype = BUS_VIRTUAL;
    dev->v_kbm->dev.parent = &interface->dev;

    __set_bit(EV_KEY, dev->v_kbm->evbit);
    __set_bit(EV_REL, dev->v_kbm->evbit);

    for (i = 1; i < 256; i++)
        __set_bit(i, dev->v_kbm->keybit);
    __set_bit(BTN_LEFT, dev->v_kbm->keybit);
    __set_bit(BTN_RIGHT, dev->v_kbm->keybit);
    __set_bit(BTN_MIDDLE, dev->v_kbm->keybit);

    __set_bit(REL_X, dev->v_kbm->relbit);
    __set_bit(REL_Y, dev->v_kbm->relbit);
    __set_bit(REL_WHEEL, dev->v_kbm->relbit);
    __set_bit(REL_HWHEEL, dev->v_kbm->relbit);

    if (input_register_device(dev->v_kbm)) {
        input_free_device(dev->v_kbm);
        goto err_unreg_idev;
    }

    mutex_lock(&g_dev_mutex);
    g_dev = dev;
    mutex_unlock(&g_dev_mutex);

    if (usb_submit_urb(dev->irq_urb, GFP_KERNEL))
        goto err_unreg_kbm;

    pr_info("gamepad_genius_maxfire_grandias_12v (Honey Bee): enabled\n");
    return 0;

err_unreg_kbm:
    mutex_lock(&g_dev_mutex);
    g_dev = NULL;
    mutex_unlock(&g_dev_mutex);
    input_unregister_device(dev->v_kbm);
err_unreg_idev:
    input_unregister_device(dev->idev);
err_free_urb:
    usb_free_urb(dev->irq_urb);
err_free_buf:
    usb_free_coherent(udev, maxp, dev->data, dev->data_dma);
err_free_dev:
    kfree(dev);
    return -ENOMEM;
}

/* Вызывается при отключении геймпада или выгрузке модуля */
static void genius_disconnect(struct usb_interface *interface)
{
    struct genius_dev *dev = usb_get_intfdata(interface);
    int maxp = dev->irq_urb->transfer_buffer_length;

    mutex_lock(&g_dev_mutex);
    if (g_dev == dev)
        g_dev = NULL;
    mutex_unlock(&g_dev_mutex);

    usb_set_intfdata(interface, NULL);
    usb_kill_urb(dev->irq_urb);
    input_unregister_device(dev->v_kbm);
	input_unregister_device(dev->idev);
    usb_free_urb(dev->irq_urb);
    usb_free_coherent(dev->udev, maxp, dev->data, dev->data_dma);
    kfree(dev);

    pr_info("gamepad_genius_maxfire_grandias_12v (Honey Bee): disabled\n");
}

static const struct usb_device_id genius_table[] = {
    { USB_DEVICE(VENDOR_ID, PRODUCT_ID) },
    { }
};
MODULE_DEVICE_TABLE(usb, genius_table);

static struct usb_driver genius_driver = {
    .name       = "gamepad_genius_maxfire_grandias_12v",
    .probe      = genius_probe,
    .disconnect = genius_disconnect,
    .id_table   = genius_table,
};

static int __init genius_init(void)
{
    int ret = misc_register(&genius_ctl_misc);
    if (ret) {
        pr_err("gamepad_genius_maxfire_grandias_12v (Honey Bee): failed to register /dev/genius_ctl: %d\n", ret);
        return ret;
    }
    ret = usb_register(&genius_driver);
    if (ret)
        misc_deregister(&genius_ctl_misc);
    return ret;
}

static void __exit genius_exit(void)
{
    usb_deregister(&genius_driver);
    misc_deregister(&genius_ctl_misc);
}

module_init(genius_init);
module_exit(genius_exit);

MODULE_LICENSE("GPL");
MODULE_AUTHOR("Stan Sparrow");
MODULE_DESCRIPTION("USB driver for gamepad_genius_maxfire_grandias_12v (Honey Bee)");