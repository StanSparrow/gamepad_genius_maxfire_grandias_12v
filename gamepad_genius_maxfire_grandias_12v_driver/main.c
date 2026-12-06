#include <linux/module.h>
#include <linux/kernel.h>
#include <linux/usb.h>
#include <linux/slab.h>
#include <linux/usb/input.h>
#include <linux/input.h>

#define VENDOR_ID  0x1a5c
#define PRODUCT_ID 0x3033

struct genius_dev {
    struct usb_device *udev;
    struct urb *irq_urb;
    unsigned char *data;
    dma_addr_t data_dma;
	struct input_dev *idev;
	char phys[64];
};

static const struct { int x, y; } hat_to_axis[16] = {
    [0] = { 0, 0 }, [1] = { 0, -1 }, [2] = { 1, -1 }, [3] = { 1, 0 },
    [4] = { 1, 1 }, [5] = { 0, 1 },  [6] = { -1, 1 }, [7] = { -1, 0 }, [8] = { -1, -1 }
};

static const unsigned short genius_btn_map[12] = {
    BTN_TRIGGER, BTN_THUMB, BTN_THUMB2, BTN_TOP,
    BTN_TOP2, BTN_PINKIE, BTN_BASE, BTN_BASE2,
    BTN_BASE3, BTN_BASE4, BTN_BASE5, BTN_BASE6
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
    int i, hat = d[4] & 0x0f;

    input_report_abs(dev->idev, ABS_X,  d[0]);
    input_report_abs(dev->idev, ABS_Y,  d[1]);
    input_report_abs(dev->idev, ABS_Z,  d[2]);
    input_report_abs(dev->idev, ABS_RZ, d[3]);

    input_report_abs(dev->idev, ABS_HAT0X, hat_to_axis[hat].x);
    input_report_abs(dev->idev, ABS_HAT0Y, hat_to_axis[hat].y);

    for (i = 0; i < 4; i++)
        input_report_key(dev->idev, genius_btn_map[i], (d[4] >> (i + 4)) & 1);
    for (i = 0; i < 8; i++)
        input_report_key(dev->idev, genius_btn_map[i + 4], (d[5] >> i) & 1);

    input_sync(dev->idev);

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

    if (usb_submit_urb(dev->irq_urb, GFP_KERNEL)) {
        goto err_free_urb;
	}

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

    pr_info("gamepad_genius_maxfire_grandias_12v (Honey Bee): enabled\n");
    return 0;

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

    usb_set_intfdata(interface, NULL);
    usb_kill_urb(dev->irq_urb);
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

module_usb_driver(genius_driver);

MODULE_LICENSE("GPL");
MODULE_AUTHOR("Stan Sparrow");
MODULE_DESCRIPTION("Simple USB driver for gamepad_genius_maxfire_grandias_12v (Honey Bee)");
