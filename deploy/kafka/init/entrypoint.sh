#!/bin/bash
# Creates the topics, SCRAM accounts and ACLs of contracts/streams.md as `admin` (see init/Provision.java).
# One JVM does everything: a JVM start costs about 10 s under the 0.5 CPU limit of this container.
set -euo pipefail

exec java -XX:+UseSerialGC -XX:TieredStopAtLevel=1 -cp '/opt/provision:/opt/kafka/libs/*' Provision
