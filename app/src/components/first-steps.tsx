import { useRouter } from "expo-router";
import { StyleSheet } from "react-native";

import { ListGroup, ListRow } from "@/components/list-group";
import { Text } from "@/components/text";
import { useT } from "@/i18n/use-language";

// What to do in a studio with nothing in it: a class type first, then a class, which needs one.
export function FirstSteps({ step }: { step: "type" | "class" }) {
  const t = useT();
  const router = useRouter();
  const typeDone = step === "class";
  return (
    <ListGroup title={t("owner.firstSteps")}>
      <ListRow
        left={<Text variant="title" style={styles.number}>{typeDone ? "\u2713" : "1"}</Text>}
        label={t("owner.addType")}
        note={typeDone ? t("owner.stepDone") : t("owner.addTypeNote")}
        muted={typeDone}
        onPress={typeDone ? undefined : () => router.push({ pathname: "/class-types/[id]", params: { id: "new" } })}
      />
      <ListRow
        left={<Text variant="title" style={styles.number}>2</Text>}
        label={t("owner.addClass")}
        note={t("owner.addClassNote")}
        muted={!typeDone}
        onPress={typeDone ? () => router.push("/session/new") : undefined}
      />
    </ListGroup>
  );
}

const styles = StyleSheet.create({
  number: { width: 16, textAlign: "center" }, // so both labels start at the same place
});
