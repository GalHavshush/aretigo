import * as SecureStore from "expo-secure-store";

// What the app remembers between starts. In a browser `storage.web.ts` takes this file's place.
// SecureStore is the iPhone Keychain / Android Keystore: encrypted and private to the app. Keys may
// only contain letters, digits, ".", "-" and "_".
export type Store = {
  get: (key: string) => Promise<string | null>;
  set: (key: string, value: string) => Promise<void>;
  remove: (key: string) => Promise<void>;
};

const phone: Store = {
  get: (key) => SecureStore.getItemAsync(key),
  set: (key, value) => SecureStore.setItemAsync(key, value),
  remove: (key) => SecureStore.deleteItemAsync(key),
};

// The two differ only in a browser: the login, and choices about this device that outlive it.
export const login = phone;
export const preferences = phone;
