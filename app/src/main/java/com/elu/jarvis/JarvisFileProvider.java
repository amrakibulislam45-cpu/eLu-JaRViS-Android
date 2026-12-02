package com.elu.jarvis;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.Environment;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import android.webkit.MimeTypeMap;
import java.io.File;
import java.io.FileNotFoundException;
import java.util.Locale;

/**
 * Minimal read-only file provider built only on the Android platform API (no AndroidX needed).
 * Lets other apps open/share files produced by eLu JaRViS. Only files inside the app's own
 * storage or shared storage can be exposed, and only for reading.
 */
public class JarvisFileProvider extends ContentProvider {
    private static String authority(Context c) { return c.getPackageName() + ".fileprovider"; }

    /** content://<package>.fileprovider/f/<file name>?p=<absolute path> */
    public static Uri uriFor(Context c, File file) {
        String path;
        try { path = file.getCanonicalPath(); } catch (Exception e) { path = file.getAbsolutePath(); }
        return new Uri.Builder().scheme("content").authority(authority(c))
                .appendPath("f").appendPath(file.getName()).appendQueryParameter("p", path).build();
    }

    private File resolve(Uri uri) throws FileNotFoundException {
        String p = uri.getQueryParameter("p");
        if (p == null || p.isEmpty()) throw new FileNotFoundException("missing path");
        try {
            File f = new File(p).getCanonicalFile();
            Context c = getContext();
            File[] roots = {c.getFilesDir(), c.getCacheDir(), Environment.getExternalStorageDirectory()};
            for (File root : roots) {
                if (root == null) continue;
                String r = root.getCanonicalPath();
                String fp = f.getPath();
                if (fp.equals(r) || fp.startsWith(r + File.separator)) {
                    if (!f.isFile()) throw new FileNotFoundException(p);
                    return f;
                }
            }
        } catch (FileNotFoundException e) { throw e; }
        catch (Exception e) { throw new FileNotFoundException(String.valueOf(e.getMessage())); }
        throw new SecurityException("File is outside the allowed folders");
    }

    @Override public boolean onCreate() { return true; }

    @Override public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        if (!"r".equals(mode)) throw new SecurityException("read-only provider");
        return ParcelFileDescriptor.open(resolve(uri), ParcelFileDescriptor.MODE_READ_ONLY);
    }

    @Override public Cursor query(Uri uri, String[] projection, String selection, String[] selectionArgs, String sortOrder) {
        try {
            File f = resolve(uri);
            String[] cols = projection != null ? projection : new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE};
            MatrixCursor cursor = new MatrixCursor(cols, 1);
            Object[] row = new Object[cols.length];
            for (int i = 0; i < cols.length; i++) {
                if (OpenableColumns.DISPLAY_NAME.equals(cols[i])) row[i] = f.getName();
                else if (OpenableColumns.SIZE.equals(cols[i])) row[i] = f.length();
            }
            cursor.addRow(row);
            return cursor;
        } catch (FileNotFoundException e) { return null; }
    }

    @Override public String getType(Uri uri) {
        String name = uri.getLastPathSegment();
        String ext = name == null ? "" : MimeTypeMap.getFileExtensionFromUrl(name);
        String mime = MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext == null ? "" : ext.toLowerCase(Locale.ROOT));
        return mime == null ? "application/octet-stream" : mime;
    }

    @Override public Uri insert(Uri uri, ContentValues values) { throw new UnsupportedOperationException("read-only"); }
    @Override public int delete(Uri uri, String selection, String[] selectionArgs) { throw new UnsupportedOperationException("read-only"); }
    @Override public int update(Uri uri, ContentValues values, String selection, String[] selectionArgs) { throw new UnsupportedOperationException("read-only"); }
}
