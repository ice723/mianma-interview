FROM maven:3.9-eclipse-temurin-17 AS build
WORKDIR /src
COPY pom.xml .
COPY mianma-server/pom.xml mianma-server/pom.xml
RUN mvn -q -DskipTests dependency:go-offline || true
COPY . .
RUN mvn -q -DskipTests package

FROM eclipse-temurin:17-jre
WORKDIR /app
COPY --from=build /src/mianma-server/target/mianma-server-0.1.0.jar app.jar
ENV JAVA_OPTS="-Xms96m -Xmx320m -XX:+UseSerialGC"
EXPOSE 8081
ENTRYPOINT ["sh", "-c", "java $JAVA_OPTS -jar app.jar"]
