import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Properties;
import java.util.concurrent.ExecutionException;
import org.apache.kafka.clients.admin.Admin;
import org.apache.kafka.clients.admin.NewTopic;
import org.apache.kafka.clients.admin.ScramCredentialInfo;
import org.apache.kafka.clients.admin.ScramMechanism;
import org.apache.kafka.clients.admin.UserScramCredentialUpsertion;
import org.apache.kafka.common.acl.AccessControlEntry;
import org.apache.kafka.common.acl.AclBinding;
import org.apache.kafka.common.acl.AclOperation;
import org.apache.kafka.common.acl.AclPermissionType;
import org.apache.kafka.common.errors.TopicExistsException;
import org.apache.kafka.common.resource.PatternType;
import org.apache.kafka.common.resource.ResourcePattern;
import org.apache.kafka.common.resource.ResourceType;

/**
 * Creates the topics, SCRAM accounts and ACLs of contracts/streams.md as `admin`, in one JVM (a JVM start
 * costs about 20 s under the 0.5 CPU limit of kafka-init). Idempotent. No account may create or delete topics.
 * Run by create-topics-and-acls.sh with the Kafka client libraries on the class path.
 */
public class Provision {
    static final String CANDLES = "market.candles.v1";
    static final String EVENTS = "strategy.events.v1";
    static final String RUNS = "strategy.runs.v1";
    static final long HOUR_MS = 3_600_000L;
    static final long DAY_MS = 24 * HOUR_MS;

    public static void main(String[] arguments) throws Exception {
        Path secrets = Path.of(System.getenv().getOrDefault("SECRETS_DIR", "/run/secrets"));
        String adminPassword = new SecretFile(secrets).read("kafka_admin_password");
        Properties properties = new Properties();
        properties.put("bootstrap.servers", System.getenv().getOrDefault("KAFKA_BOOTSTRAP", "kafka:9092"));
        properties.put("security.protocol", "SASL_PLAINTEXT");
        properties.put("sasl.mechanism", "SCRAM-SHA-512");
        properties.put("sasl.jaas.config", "org.apache.kafka.common.security.scram.ScramLoginModule required username=\"admin\" password=\"" + adminPassword + "\";");
        try (Admin admin = Admin.create(properties)) {
            new Topics(admin).ensure(List.of(
                new Topic(CANDLES, HOUR_MS),
                new Topic(EVENTS, 7 * DAY_MS),
                new Topic(RUNS, DAY_MS)));
            new Accounts(admin, new SecretFile(secrets)).ensure(
                List.of("market-data", "strategy-execution", "strategy-management", "strategy-outcomes", "gateway"));
            Access access = new Access(admin);
            access.produce("market-data", CANDLES);
            access.produce("strategy-execution", EVENTS);
            access.consume("strategy-execution", "strategy-run-", CANDLES);
            access.produce("strategy-management", RUNS);
            access.consume("strategy-outcomes", "strategy-outcomes", EVENTS);
            access.consume("gateway", "gateway-", CANDLES, EVENTS, RUNS);
            access.apply();
        }
        System.out.println("topics, accounts and ACLs ready");
    }
}

record Topic(String name, long retentionMs) {
}

class SecretFile {
    private final Path directory;

    SecretFile(Path directory) {
        this.directory = directory;
    }

    String read(String name) throws java.io.IOException {
        return Files.readString(directory.resolve(name), StandardCharsets.UTF_8).strip();
    }
}

class Topics {
    private static final int PARTITIONS = 1;
    private static final short REPLICATION_FACTOR = 1;
    private final Admin admin;

    Topics(Admin admin) {
        this.admin = admin;
    }

    void ensure(List<Topic> topics) throws InterruptedException {
        for (Topic topic : topics) {
            System.out.println("ensuring topic " + topic.name() + " (retention.ms=" + topic.retentionMs() + ")");
            NewTopic created = new NewTopic(topic.name(), PARTITIONS, REPLICATION_FACTOR)
                .configs(Map.of("retention.ms", Long.toString(topic.retentionMs())));
            try {
                admin.createTopics(List.of(created)).all().get();
            } catch (ExecutionException error) {
                if (!(error.getCause() instanceof TopicExistsException)) {
                    throw new IllegalStateException("create topic " + topic.name(), error.getCause());
                }
            }
        }
    }
}

class Accounts {
    private static final int SCRAM_ITERATIONS = 4096;
    private final Admin admin;
    private final SecretFile secrets;

    Accounts(Admin admin, SecretFile secrets) {
        this.admin = admin;
        this.secrets = secrets;
    }

    void ensure(List<String> accounts) throws Exception {
        List<UserScramCredentialUpsertion> upsertions = new ArrayList<>();
        for (String account : accounts) {
            System.out.println("ensuring SCRAM account " + account);
            String password = secrets.read("kafka_" + account.replace('-', '_') + "_password");
            upsertions.add(new UserScramCredentialUpsertion(
                account, new ScramCredentialInfo(ScramMechanism.SCRAM_SHA_512, SCRAM_ITERATIONS), password));
        }
        admin.alterUserScramCredentials(new ArrayList<>(upsertions)).all().get();
    }
}

class Access {
    private static final String ANY_HOST = "*";
    private final Admin admin;
    private final List<AclBinding> bindings = new ArrayList<>();

    Access(Admin admin) {
        this.admin = admin;
    }

    void produce(String account, String topic) {
        allow(account, ResourceType.TOPIC, topic, PatternType.LITERAL, AclOperation.WRITE, AclOperation.DESCRIBE);
        allow(account, ResourceType.CLUSTER, "kafka-cluster", PatternType.LITERAL, AclOperation.IDEMPOTENT_WRITE);
    }

    void consume(String account, String groupPrefix, String... topics) {
        for (String topic : topics) {
            allow(account, ResourceType.TOPIC, topic, PatternType.LITERAL, AclOperation.READ, AclOperation.DESCRIBE);
        }
        allow(account, ResourceType.GROUP, groupPrefix, PatternType.PREFIXED, AclOperation.READ);
    }

    void apply() throws Exception {
        System.out.println("ensuring " + bindings.size() + " ACLs");
        admin.createAcls(bindings).all().get();
    }

    private void allow(String account, ResourceType type, String name, PatternType pattern, AclOperation... operations) {
        for (AclOperation operation : operations) {
            bindings.add(new AclBinding(
                new ResourcePattern(type, name, pattern),
                new AccessControlEntry("User:" + account, ANY_HOST, operation, AclPermissionType.ALLOW)));
        }
    }
}
