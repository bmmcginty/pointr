# POINTR

A BLE mouse controllable via websocket and keyboard.

## Warning

This tool will allow anyone to access a virtual mouse attached to your mobile device, so long as it is running.
Take appropriate precautions.

## Platforms

This tool has been tested on kernel version 6.15 with an iPhone 13.
It should work with any linux kernel running 6.1 or later, that allows bluez to be controlled via dbus.

## What is it again?

Let's say you have an iPhone you want to control, but you don't want to touch the actual device. We'll call this md.
Run this tool on a host, let's call it h1.
Connect md to h1 via bluetooth, authorizing the connection when prompted.
The iPhone will see a "pointing device", and you can control the pointer from your keyboard or a web browser.
It also helps in situations where you have your screen mirrored to a caller or app, and you need the remote party to click on something.

## Usage

### Hardware

When you run the below, either via CLI or websocket, you'll see lines like "advertising" or "connection from $long_string".
As soon as you see the string "advertising", you should also see a new host show up in the bluetooth devices list on your mobile device.
The new host will typically be named with the hostname of the machine you're running POINTR on, though it could also show up as `pointr`.
Connect to that new host from your mobile device.
You might be prompted to allow pairing. Follow the prompts to pair and authorize as needed.

### CLI

`sudo python pointr_client.py`

This will run a CLI client.
You can press:
* j=left
* k=down
* l=right
* i=up
* a=left click
* b=middle click
* c=right click

### Websocket

`crystal build pointr`
`sudo ./pointr`

You can use ngrok or something similar to expose this tool to the internet.
This tool creates a web server listening on a unix socket at /tmp/pointr.sock.
That socket is world readable and writable by default.
After setting up a reverse proxy to send your traffic to /tmp/pointr.sock, opening https://<host>/ will present you with a single large page, containing one canvas element.
You can move your mouse around inside that element, and the BLE mouse should mirror your movements, more or less.
