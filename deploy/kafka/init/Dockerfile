# Image of kafka-init: the broker image plus the compiled Provision tool. The broker image ships only a JRE,
# so the tool is compiled in a JDK stage against the client libraries of the same Kafka version.
FROM eclipse-temurin:21.0.13_9-jdk-alpine-3.24 AS build
COPY --from=apache/kafka:4.0.0 /opt/kafka/libs /kafka-libs
COPY Provision.java /src/Provision.java
RUN javac --release 21 -cp '/kafka-libs/*' -d /out /src/Provision.java

FROM apache/kafka:4.0.0
COPY --from=build /out /opt/provision
COPY entrypoint.sh /opt/provision/entrypoint.sh
USER 1000:1000
