#!/bin/sh
# Health is "the broker accepts connections on its internal listener". A TCP check costs nothing; the previous
# authenticated metadata request started a JVM on every interval and dominated the CPU load of the stack.
# kafka-init still verifies authentication and topics before any client service starts.
exec nc -z -w 3 localhost 9092
