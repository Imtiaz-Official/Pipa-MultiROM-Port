package com.pipa.facehal;

import android.util.Log;

import com.megvii.facepp.sdk.UnlockEncryptor;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.security.SecureRandom;
import java.util.Arrays;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;

public final class MegviiEncryptor implements UnlockEncryptor {
    private static final String TAG = "PipaFaceEncryptor";
    private static final int IV_LEN = 12;
    private SecretKey mKey;

    public MegviiEncryptor(File dbDir) {
        loadOrCreateKey(new File(dbDir, "aes.key"));
    }

    private void loadOrCreateKey(File keyFile) {
        try {
            if (keyFile.isFile() && keyFile.length() == 32) {
                byte[] kb = new byte[32];
                try (FileInputStream in = new FileInputStream(keyFile)) {
                    int off = 0;
                    while (off < kb.length) {
                        int n = in.read(kb, off, kb.length - off);
                        if (n < 0) break;
                        off += n;
                    }
                    if (off == 32) {
                        mKey = new SecretKeySpec(kb, "AES");
                        return;
                    }
                }
            }
            KeyGenerator kg = KeyGenerator.getInstance("AES");
            kg.init(256, new SecureRandom());
            mKey = kg.generateKey();
            try (FileOutputStream out = new FileOutputStream(keyFile)) {
                out.write(mKey.getEncoded());
            }
        } catch (Throwable t) {
            Log.e(TAG, "Failed AES key setup", t);
        }
    }

    @Override
    public byte[] encrypt(byte[] plain) {
        if (plain == null || mKey == null) return new byte[0];
        try {
            Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(Cipher.ENCRYPT_MODE, mKey);
            byte[] enc = c.doFinal(plain);
            byte[] iv = c.getIV();
            if (iv == null || iv.length != IV_LEN) return new byte[0];
            ByteArrayOutputStream bos = new ByteArrayOutputStream(IV_LEN + enc.length);
            bos.write(iv);
            bos.write(enc);
            return bos.toByteArray();
        } catch (Throwable t) {
            Log.e(TAG, "encrypt failed", t);
            return new byte[0];
        }
    }

    @Override
    public byte[] decrypt(byte[] cipherBytes) {
        if (cipherBytes == null || mKey == null || cipherBytes.length <= IV_LEN) return new byte[0];
        try {
            byte[] iv = Arrays.copyOfRange(cipherBytes, 0, IV_LEN);
            byte[] body = Arrays.copyOfRange(cipherBytes, IV_LEN, cipherBytes.length);
            Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(Cipher.DECRYPT_MODE, mKey, new GCMParameterSpec(128, iv));
            return c.doFinal(body);
        } catch (Throwable t) {
            Log.e(TAG, "decrypt failed", t);
            return new byte[0];
        }
    }
}
