#!/usr/bin/env python3

import dbus
import dbus.exceptions
import dbus.mainloop.glib
import dbus.service
from dbus import Array, Dictionary, Byte, Boolean
from gi.repository import GLib
import os
import json
import sys
import tty
import threading
import queue

try:
    from gi.repository import GObject
except ImportError:
    import gobject as GObject

mainloop = None

BLUEZ_SERVICE_NAME = 'org.bluez'
GATT_MANAGER_IFACE = 'org.bluez.GattManager1'
DBUS_OM_IFACE = 'org.freedesktop.DBus.ObjectManager'
DBUS_PROP_IFACE = 'org.freedesktop.DBus.Properties'
GATT_SERVICE_IFACE = 'org.bluez.GattService1'
GATT_CHRC_IFACE = 'org.bluez.GattCharacteristic1'
GATT_DESC_IFACE = 'org.bluez.GattDescriptor1'


class InputReader(threading.Thread):
    def __init__(self, fh, oq):
        self.fh = fh
        self.oq = oq
        threading.Thread.__init__(self)

    def run(self):
        a = [0, 0, 0]
        while 1:
            packet = self.read()
            self.oq.put(packet)

    def read(self):
        return json.loads(self.fh.readline().strip())


class Agent(dbus.service.Object):
    def __init__(self, bus, path):
        self.bus = bus
        super().__init__(bus, path)

    @dbus.service.method("org.bluez.Agent1",
                         in_signature="o", out_signature="")
    def RequestAuthorization(self, device):
        # Called to authorize pairing - allow it
        print("RequestAuthorization for", device)
        return

    @dbus.service.method("org.bluez.Agent1",
                         in_signature="o", out_signature="s")
    def RequestPinCode(self, device):
        print("RequestPinCode for", device)
        return "0000"

    @dbus.service.method("org.bluez.Agent1",
                         in_signature="o", out_signature="u")
    def RequestPasskey(self, device):
        print("RequestPasskey for", device)
        return dbus.UInt32(0)

    @dbus.service.method("org.bluez.Agent1",
                         in_signature="o", out_signature="")
    def Cancel(self, device):
        print("Agent Cancel called for", device)


class Application(dbus.service.Object):
    def __init__(self, bus, iq):
        self.iq = iq
        self.path = '/'
        self.services = []
        dbus.service.Object.__init__(self, bus, self.path)
        self.add_service(HIDService(bus, 0, self.iq))
        self.add_service(DeviceInfoService(bus, 1))

    def get_path(self):
        return dbus.ObjectPath(self.path)

    def add_service(self, service):
        self.services.append(service)

    @dbus.service.method(DBUS_OM_IFACE, out_signature='a{oa{sa{sv}}}')
    def GetManagedObjects(self):
        response = {}
        for service in self.services:
            response[service.get_path()] = service.get_properties()
            chrcs = service.get_characteristics()
            for chrc in chrcs:
                response[chrc.get_path()] = chrc.get_properties()
                descs = chrc.get_descriptors()
                for desc in descs:
                    response[desc.get_path()] = desc.get_properties()
        return response


class Service(dbus.service.Object):
    PATH_BASE = '/org/bluez/example/service'

    def __init__(self, bus, index, uuid, primary):
        self.path = self.PATH_BASE + str(index)
        self.bus = bus
        self.uuid = uuid
        self.primary = primary
        self.characteristics = []
        dbus.service.Object.__init__(self, bus, self.path)

    def get_properties(self):
        return {GATT_SERVICE_IFACE: {'UUID': self.uuid, 'Primary': self.primary,
                                     'Characteristics': dbus.Array(self.get_characteristic_paths(), signature='o')}}

    def get_path(self):
        return dbus.ObjectPath(self.path)

    def add_characteristic(self, characteristic):
        self.characteristics.append(characteristic)

    def get_characteristic_paths(self):
        result = []
        for chrc in self.characteristics:
            result.append(chrc.get_path())
        return result

    def get_characteristics(self):
        return self.characteristics

    @dbus.service.method(DBUS_PROP_IFACE, in_signature='s', out_signature='a{sv}')
    def GetAll(self, interface):
        if interface != GATT_SERVICE_IFACE:
            raise InvalidArgsException()
        return self.get_properties()[GATT_SERVICE_IFACE]


class Characteristic(dbus.service.Object):
    def __init__(self, bus, index, uuid, flags, service):
        self.path = service.path + '/char' + str(index)
        self.bus = bus
        self.uuid = uuid
        self.service = service
        self.flags = flags
        self.descriptors = []
        dbus.service.Object.__init__(self, bus, self.path)

    def get_properties(self):
        return {GATT_CHRC_IFACE: {'Service': self.service.get_path(), 'UUID': self.uuid,
                                  'Flags': self.flags, 'Descriptors': dbus.Array(self.get_descriptor_paths(), signature='o')}}

    def get_path(self):
        return dbus.ObjectPath(self.path)

    def add_descriptor(self, descriptor):
        self.descriptors.append(descriptor)

    def get_descriptor_paths(self):
        result = []
        for desc in self.descriptors:
            result.append(desc.get_path())
        return result

    def get_descriptors(self):
        return self.descriptors

    @dbus.service.method(DBUS_PROP_IFACE, in_signature='s', out_signature='a{sv}')
    def GetAll(self, interface):
        if interface != GATT_CHRC_IFACE:
            raise InvalidArgsException()

        return self.get_properties()[GATT_CHRC_IFACE]

    @dbus.service.method(GATT_CHRC_IFACE, in_signature='a{sv}', out_signature='ay')
    def ReadValue(self, options):
        print('ReadValue error')
        raise NotSupportedException()

    @dbus.service.method(GATT_CHRC_IFACE, in_signature='aya{sv}')
    def WriteValue(self, value, options):
        print('WriteValue error')
        raise NotSupportedException()

    @dbus.service.method(GATT_CHRC_IFACE)
    def StartNotify(self):
        print('StartNotify error')
        raise NotSupportedException()

    @dbus.service.method(GATT_CHRC_IFACE)
    def StopNotify(self):
        print('StopNotify error')
        raise NotSupportedException()

    @dbus.service.signal(DBUS_PROP_IFACE, signature='sa{sv}as')
    def PropertiesChanged(self, interface, changed, invalidated):
        pass

    @dbus.service.signal(DBUS_PROP_IFACE, signature='ay')
    def ReportValueChanged(self, reportValue):
        pass


class Descriptor(dbus.service.Object):
    def __init__(self, bus, index, uuid, flags, characteristic):
        self.path = characteristic.path + '/desc' + str(index)
        self.bus = bus
        self.uuid = uuid
        self.flags = flags
        self.chrc = characteristic
        dbus.service.Object.__init__(self, bus, self.path)

    def get_properties(self):
        return {GATT_DESC_IFACE: {'Characteristic': self.chrc.get_path(), 'UUID': self.uuid, 'Flags': self.flags, }}

    def get_path(self):
        return dbus.ObjectPath(self.path)

    @dbus.service.method(DBUS_PROP_IFACE, in_signature='s', out_signature='a{sv}')
    def GetAll(self, interface):
        if interface != GATT_DESC_IFACE:
            raise InvalidArgsException()

        return self.get_properties()[GATT_DESC_IFACE]

    @dbus.service.method(GATT_DESC_IFACE, in_signature='a{sv}', out_signature='ay')
    def ReadValue(self, options):
        print('ReadValue error')
        raise NotSupportedException()

    @dbus.service.method(GATT_DESC_IFACE, in_signature='aya{sv}')
    def WriteValue(self, value, options):
        print('WriteValue error')
        raise NotSupportedException()


class DeviceInfoService(Service):
    SERVICE_UUID = '180A'

    def __init__(self, bus, index):
        Service.__init__(self, bus, index, self.SERVICE_UUID, True)
        self.add_characteristic(VendorCharacteristic(bus, 0, self))
        self.add_characteristic(ProductCharacteristic(bus, 1, self))
        self.add_characteristic(VersionCharacteristic(bus, 2, self))


class VendorCharacteristic(Characteristic):
    CHARACTERISTIC_UUID = '2A29'

    def __init__(self, bus, index, service):
        Characteristic.__init__(
            self, bus, index, self.CHARACTERISTIC_UUID, ["read"], service)
        self.value = dbus.Array(
            'Mouse'.encode(), signature=dbus.Signature('y'))

    def ReadValue(self, options):
        return self.value


class ProductCharacteristic(Characteristic):
    CHARACTERISTIC_UUID = '2A24'

    def __init__(self, bus, index, service):
        Characteristic.__init__(
            self, bus, index, self.CHARACTERISTIC_UUID, ["read"], service)
        self.value = dbus.Array(
            'Mouse'.encode(), signature=dbus.Signature('y'))

    def ReadValue(self, options):
        return self.value


class VersionCharacteristic(Characteristic):
    CHARACTERISTIC_UUID = '2A28'

    def __init__(self, bus, index, service):
        Characteristic.__init__(
            self, bus, index, self.CHARACTERISTIC_UUID, ["read"], service)
        self.value = dbus.Array(
            '0.0.0'.encode(), signature=dbus.Signature('y'))

    def ReadValue(self, options):
        return self.value


class HIDService(Service):
    SERVICE_UUID = '1812'

    def __init__(self, bus, index, iq):
        self.iq = iq
        Service.__init__(self, bus, index, self.SERVICE_UUID, True)
        self.protocolMode = ProtocolModeCharacteristic(bus, 0, self)
        self.hidInfo = HIDInfoCharacteristic(bus, 1, self)
        self.controlPoint = ControlPointCharacteristic(bus, 2, self)
        self.reportMap = ReportMapCharacteristic(bus, 3, self)
        self.report1 = Report1Characteristic(bus, 4, self, iq=self.iq)
        self.add_characteristic(self.protocolMode)
        self.add_characteristic(self.hidInfo)
        self.add_characteristic(self.controlPoint)
        self.add_characteristic(self.reportMap)
        self.add_characteristic(self.report1)


class ProtocolModeCharacteristic(Characteristic):
    CHARACTERISTIC_UUID = '2A4E'

    def __init__(self, bus, index, service):

        Characteristic.__init__(self, bus, index, self.CHARACTERISTIC_UUID, ["read",
                                                                             "write-without-response"], service)

        self.parent = service
        self.value = dbus.Array(bytearray.fromhex(
            '01'), signature=dbus.Signature('y'))

    def ReadValue(self, options):
        return self.value

    def WriteValue(self, value, options):
        self.value = value


class HIDInfoCharacteristic(Characteristic):
    CHARACTERISTIC_UUID = '2A4A'

    def __init__(self, bus, index, service):
        Characteristic.__init__(
            self, bus, index, self.CHARACTERISTIC_UUID, ['read'], service)
        self.value = dbus.Array(bytearray.fromhex(
            '01110002'), signature=dbus.Signature('y'))

    def ReadValue(self, options):
        return self.value


class ControlPointCharacteristic(Characteristic):
    CHARACTERISTIC_UUID = '2A4C'

    def __init__(self, bus, index, service):
        Characteristic.__init__(self, bus, index, self.CHARACTERISTIC_UUID,
                                ["write-without-response"], service)
        self.value = dbus.Array(bytearray.fromhex(
            '00'), signature=dbus.Signature('y'))

    def WriteValue(self, value, options):
        self.value = value


class ReportMapCharacteristic(Characteristic):
    CHARACTERISTIC_UUID = '2A4B'

    def __init__(self, bus, index, service):
        Characteristic.__init__(
            self, bus, index, self.CHARACTERISTIC_UUID, ['read'], service)
        self.value = dbus.Array(bytearray.fromhex(
            '05010902A10185010901A100050919012903150025019503750181029501750581010501093009311581257F750895028106C0C0'))

    def ReadValue(self, options):
        return self.value


class Report1Characteristic(Characteristic):
    CHARACTERISTIC_UUID = '2A4D'

    def __init__(self, bus, index, service, iq):
        self.iq = iq
        Characteristic.__init__(self, bus, index, self.CHARACTERISTIC_UUID, [
                                'secure-read', 'notify'], service)
        self.add_descriptor(Report1ReferenceDescriptor(bus, 1, self))
        self.value = [dbus.Byte(0x00), dbus.Byte(0x00), dbus.Byte(0x00)]

    def send(self):
        global fd
        # read Pi mouse data
#    buf = fd.read(3)
        try:
            buf = self.iq.get(timeout=0.01)
        except (queue.Empty, TimeoutError) as e:
            buf = None
        if (buf != None and len(buf) == 3):
            # assumes that mouse sends 3 bytes: buf[0]=button buf[1]=x buf[2]=y
            # modify the data here - as an example the y sign is reversed
            buf[2] = -buf[2]
            buf[1] &= 0xff
            buf[2] &= 0xff
            print((buf[0], buf[1], buf[2]))
            # send 3 bytes as notification to client device
            self.PropertiesChanged(GATT_CHRC_IFACE, {'Value': [dbus.Byte(
                buf[0]), dbus.Byte(
                buf[1]), dbus.Byte(
                buf[2])]}, [])
        return True

    def ReadValue(self, options):
        return self.value

    def WriteValue(self, value, options):
        self.value = value

    def StartNotify(self):
        print('Start notify')
        # poll mouse input every 10ms
        GLib.timeout_add(10, self.send)

    def StopNotify(self):
        print('Stop report')


class Report1ReferenceDescriptor(Descriptor):
    DESCRIPTOR_UUID = '2908'

    def __init__(self, bus, index, characteristic):
        Descriptor.__init__(self, bus, index, self.DESCRIPTOR_UUID, [
                            'read'], characteristic)
        self.value = dbus.Array(bytearray.fromhex(
            '0101'), signature=dbus.Signature('y'))

    def ReadValue(self, options):
        return self.value


def register_app_cb():
    print('Advertising as an HID mouse. CTL-C to exit')


def register_app_error_cb(error):
    print('Failed to register application: ' + str(error))
    mainloop.quit()


def register_ad_cb():
    # Advertisement registered OK
    return


def register_ad_error_cb(error):
    print('Error: Failed to register advertisement: ' + str(error))
    mainloop.quit()


class Advertisement(dbus.service.Object):
    PATH_BASE = '/org/bluez/example/advertisement'

    def __init__(self, bus, index, advertising_type):

        self.path = self.PATH_BASE + str(index)
        self.bus = bus
        self.ad_type = advertising_type
        self.service_uuids = ["1812", "1800", "1801", "180A"]
        self.manufacturer_data = None
        self.solicit_uuids = None
        self.service_data = None
        self.local_name = "pointr"
        self.minint = 80
        self.maxint = 160
        self.include_tx_power = False
        self.data = None
        self.discoverable = True
        self.flags = 6

        dbus.service.Object.__init__(self, bus, self.path)

    def get_properties(self):
        properties = dict()
        properties['Type'] = self.ad_type

        if self.local_name is not None:
            properties['LocalName'] = dbus.String(self.local_name)
        if self.discoverable is not None and self.discoverable == True:
            properties['Discoverable'] = dbus.Boolean(self.discoverable)
        if self.service_uuids is not None and self.discoverable == True:
            properties['ServiceUUIDs'] = dbus.Array(
                self.service_uuids, signature='s')

#    properties['MinInterval'] = dbus.Int32(self.minint)
#    properties['MaxInterval'] = dbus.Int32(self.maxint)
        return properties
# {"org.bluez.LEAdvertisingManager1": properties}

    def get_path(self):
        return dbus.ObjectPath(self.path)

    @dbus.service.method("org.freedesktop.DBus.Properties",
                         in_signature='s',
                         out_signature='a{sv}')
    def GetAll(self, interface):
        print("getall", interface)
        if interface != "org.bluez.LEAdvertisement1":
            raise InvalidArgsException()
        p = self.get_properties()
# ["org.bluez.LEAdvertisingManager1"]
#    print(p)
        return p

    @dbus.service.method("org.bluez.LEAdvertisingManager1",
                         in_signature='',
                         out_signature='')
    def Release(self):
        print('%s: Released' % self.path)


class InvalidArgsException(dbus.exceptions.DBusException):
    _dbus_error_name = 'org.freedesktop.DBus.Error.InvalidArgs'


class NotSupportedException(dbus.exceptions.DBusException):
    _dbus_error_name = 'org.bluez.Error.NotSupported'


class NotPermittedException(dbus.exceptions.DBusException):
    _dbus_error_name = 'org.bluez.Error.NotPermitted'


class InvalidValueLengthException(dbus.exceptions.DBusException):
    _dbus_error_name = 'org.bluez.Error.InvalidValueLength'


class FailedException(dbus.exceptions.DBusException):
    _dbus_error_name = 'org.bluez.Error.Failed'


class P:
    def __init__(self, dev="hci1", pipe=None):
        self.iq = queue.Queue()
        self.fh = open(pipe, "r")
        self.adapter_path = "/org/bluez/%s" % (dev,)
        dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
        self.loop = GLib.MainLoop()
        self.bus = dbus.SystemBus()
        self.adapter_obj = self.bus.get_object(
            BLUEZ_SERVICE_NAME, self.adapter_path)
        self.service_manager = dbus.Interface(
            self.adapter_obj,
            GATT_MANAGER_IFACE)
        self.advertisement_manager = dbus.Interface(
            self.bus.get_object(BLUEZ_SERVICE_NAME, self.adapter_path),
            "org.bluez.LEAdvertisingManager1")
        self.adv = Advertisement(self.bus, 0, 'peripheral')
        self.app = Application(self.bus, iq=self.iq)
        self.setup_agent()
        self.inp = InputReader(oq=self.iq, fh=self.fh)
        self.inp.start()

    # Just initing our above agent in dbus will let dbus call that class given it's path.

    def setup_agent(self,
                    AGENT_PATH="/com/example/agent",
                    AGENT_CAPABILITY="NoInputNoOutput"):
        self.agent = Agent(self.bus, AGENT_PATH)
       # NoInputNoOutput => Just-Works will be enough for typical HID
        manager = dbus.Interface(
            self.bus.get_object("org.bluez", "/org/bluez"),
            "org.bluez.AgentManager1")
        # register our agent
        manager.RegisterAgent(AGENT_PATH, AGENT_CAPABILITY)
        # do not register as default agent since we'll force pairing upon connection ourselves
        # manager.RequestDefaultAgent(AGENT_PATH)

    def pair_and_trust_device(self, device_path):
        dev = self.bus.get_object("org.bluez", device_path)
        dev_props = dbus.Interface(dev, "org.freedesktop.DBus.Properties")
        dev_iface = dbus.Interface(dev, "org.bluez.Device1")
        print("Pairing with", device_path)
        # blocks until paired (may throw)
        dev_iface.Pair()
        print("Pair complete, setting Trusted")
        dev_props.Set("org.bluez.Device1", "Trusted", Boolean(1))
        # optionally connect HID profile:
        try:
            dev_iface.Connect()   # connects auto-connectable profiles (HID)
        except Exception as e:
            print("Connect failed (maybe already connected):", e)

    def run(self):
        GLib.idle_add(self.run_once)
        self.loop.run()

    def run_once(self):
        self.bus.add_signal_receiver(
            self.on_interface_add,
            dbus_interface="org.freedesktop.DBus.ObjectManager",
            signal_name="InterfacesAdded")
        # register the app; if it's successful, have it register the adv.
        self.service_manager.RegisterApplication(
            self.app.get_path(),
            {},
            reply_handler=self.on_app_register_success,
            error_handler=self.on_app_register_fail)
        return False

    def on_interface_add(self, path, interfaces):
        if "org.bluez.Device1" not in interfaces:
            print("unknown device added", path, ", ".join(
                [str(i) for i in interfaces.keys()]))
            return
        print("New device connected:", path)
        try:
            self.pair_and_trust_device(path)
        except Exception as e:
            print("Pairing failed:", e)

    def on_app_register_success(self):
        self.advertisement_manager.RegisterAdvertisement(
            self.adv.get_path(),
            {},
            reply_handler=self.on_advertisement_register_success,
            error_handler=self.on_advertisement_register_fail)

    def on_app_register_fail(self, e):
        print(e)
        raise e

    def on_advertisement_register_success(self):
        print("advertising")

    def on_advertisement_register_fail(self, e):
        print(e)
        raise e


a = P(pipe=sys.argv[1])
a.run()
