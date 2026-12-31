#!/usr/bin/env python3
"""Switches an Ultimarc ServoStik between 4 and 8 ways: sudo python3 servostik.py 4  (or 8)"""
import ctypes
import fcntl
import glob
import os
import sys

VENDOR, PRODUCT = 'd209', '1700'

# From linux/usbdevice_fs.h.
READ_WRITE = 3
CONTROL, IOCTL, DISCONNECT = 0, 18, 22

# The message the stick understands: a HID report, to interface 0.
SET_REPORT = dict(request_type=0x21, request=9, value=0x0200, index=0, length=4, timeout=2000)


class ControlTransfer(ctypes.Structure):
    """struct usbdevfs_ctrltransfer"""

    _fields_ = [
        ('request_type', ctypes.c_uint8),
        ('request', ctypes.c_uint8),
        ('value', ctypes.c_uint16),
        ('index', ctypes.c_uint16),
        ('length', ctypes.c_uint16),
        ('timeout', ctypes.c_uint32),
        ('data', ctypes.c_void_p),
    ]


class DriverCommand(ctypes.Structure):
    """struct usbdevfs_ioctl"""

    _fields_ = [('interface', ctypes.c_int), ('code', ctypes.c_int), ('data', ctypes.c_void_p)]


def _usb_code(number, argument=None):
    """The number of a USB ioctl, as the macros _IO and _IOWR of the kernel make it."""
    size = ctypes.sizeof(argument) if argument else 0
    direction = READ_WRITE if argument else 0
    return direction << 30 | size << 16 | ord('U') << 8 | number


def _read(path):
    with open(path) as file:
        return file.read().strip()


def _sticks():
    """The device files of all ServoStiks."""
    for vendor_file in glob.glob('/sys/bus/usb/devices/*/idVendor'):
        folder = os.path.dirname(vendor_file)
        if _read(vendor_file) == VENDOR and _read(folder + '/idProduct') == PRODUCT:
            yield '/dev/bus/usb/%03d/%03d' % (int(_read(folder + '/busnum')), int(_read(folder + '/devnum')))


def _switch(path, eight_ways):
    with open(path, 'wb', buffering=0) as stick:
        try:
            # The usual driver for keyboards and sticks has to let go of it first.
            command = DriverCommand(0, _usb_code(DISCONNECT), None)
            fcntl.ioctl(stick, _usb_code(IOCTL, DriverCommand), command)
        except OSError:
            pass  # it had already
        message = (ctypes.c_uint8 * 4)(0x00, 0xdd, 0x00, eight_ways)
        transfer = ControlTransfer(data=ctypes.cast(message, ctypes.c_void_p), **SET_REPORT)
        fcntl.ioctl(stick, _usb_code(CONTROL, ControlTransfer), transfer)


def main():
    eight_ways = sys.argv[1:2] == ['8']
    found = False
    for path in _sticks():
        found = True
        _switch(path, eight_ways)
        print('ServoStik set to', 8 if eight_ways else 4)
    if not found:
        sys.exit('no ServoStik found on USB')


if __name__ == '__main__':
    main()
