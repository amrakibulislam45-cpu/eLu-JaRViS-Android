package com.elu.jarvis;

import android.content.Context;
import android.content.SharedPreferences;
import android.os.Build;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;

import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/** AES-GCM secret vault whose encryption key is generated and protected by Android Keystore. */
public final class ApiKeyVault {
    private static final String KEY_ALIAS = "elu.jarvis.api.vault.aesgcm.v1";
    private static final String PREFS = "elu_jarvis_encrypted_vault_v1";
    private static final String ANDROID_KEY_STORE = "AndroidKeyStore";
    private static volatile Context app;

    private ApiKeyVault() {}

    public static void initialize(Context context) {
        if (Build.VERSION.SDK_INT < 23) throw new IllegalStateException("Android Keystore AES-GCM requires API 23+");
        app = context.getApplicationContext();
    }

    public static boolean isInitialized() { return app != null && Build.VERSION.SDK_INT >= 23; }

    private static SharedPreferences prefs() {
        if (!isInitialized()) throw new IllegalStateException("API vault is not initialized");
        return app.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    private static void validateName(String name) {
        if (name == null || !name.matches("[A-Z][A-Z0-9_]{1,80}"))
            throw new IllegalArgumentException("Invalid secret alias");
    }

    private static SecretKey getOrCreateKey() throws Exception {
        KeyStore store = KeyStore.getInstance(ANDROID_KEY_STORE);
        store.load(null);
        java.security.Key existing = store.getKey(KEY_ALIAS, null);
        if (existing instanceof SecretKey) return (SecretKey) existing;
        KeyGenerator generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, ANDROID_KEY_STORE);
        KeyGenParameterSpec spec = new KeyGenParameterSpec.Builder(KEY_ALIAS,
                KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setRandomizedEncryptionRequired(true)
                .setKeySize(256)
                .build();
        generator.init(spec);
        return generator.generateKey();
    }

    public static synchronized void putSecret(String name, String value) throws Exception {
        validateName(name);
        if (value == null || value.isEmpty()) { deleteSecret(name); return; }
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, getOrCreateKey());
        cipher.updateAAD(name.getBytes(StandardCharsets.UTF_8));
        byte[] encrypted = cipher.doFinal(value.getBytes(StandardCharsets.UTF_8));
        String record = Base64.encodeToString(cipher.getIV(), Base64.NO_WRAP) + "." +
                Base64.encodeToString(encrypted, Base64.NO_WRAP);
        if (!prefs().edit().putString(name, record).commit()) throw new IllegalStateException("Could not persist encrypted secret");
    }

    public static synchronized String getSecret(String name) throws Exception {
        validateName(name);
        String record = prefs().getString(name, null);
        if (record == null || record.isEmpty()) return null;
        String[] parts = record.split("\\.", 2);
        if (parts.length != 2) throw new IllegalStateException("Encrypted vault record is malformed");
        byte[] iv = Base64.decode(parts[0], Base64.NO_WRAP);
        byte[] encrypted = Base64.decode(parts[1], Base64.NO_WRAP);
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, getOrCreateKey(), new GCMParameterSpec(128, iv));
        cipher.updateAAD(name.getBytes(StandardCharsets.UTF_8));
        return new String(cipher.doFinal(encrypted), StandardCharsets.UTF_8);
    }

    public static synchronized void deleteSecret(String name) {
        validateName(name);
        if (!prefs().edit().remove(name).commit()) throw new IllegalStateException("Could not delete vault record");
    }

    public static synchronized boolean containsSecret(String name) {
        validateName(name);
        return prefs().contains(name);
    }
}
