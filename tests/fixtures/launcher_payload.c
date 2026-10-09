#define UNICODE
#define _UNICODE
#include <windows.h>
#include <stdio.h>
#include <wchar.h>

static void json_string(FILE *file, const wchar_t *value)
{
    char bytes[32768];
    const unsigned char *p;
    WideCharToMultiByte(CP_UTF8, 0, value, -1, bytes, sizeof(bytes), NULL, NULL);
    fputc('"', file);
    for (p = (const unsigned char *)bytes; *p; ++p) {
        if (*p == '"' || *p == '\\')
            fputc('\\', file);
        if (*p < 32)
            fprintf(file, "\\u%04x", *p);
        else
            fputc(*p, file);
    }
    fputc('"', file);
}

int wmain(int argc, wchar_t **argv)
{
    wchar_t output[32768], cwd[32768];
    FILE *file;
    int i;
    if (!GetEnvironmentVariableW(L"CRATOR_TEST_RECORD", output, 32768) || !GetCurrentDirectoryW(32768, cwd)
        || _wfopen_s(&file, output, L"wb"))
        return 1;
    fputs("{\"cwd\":", file);
    json_string(file, cwd);
    fputs(",\"args\":[", file);
    for (i = 1; i < argc; ++i) {
        if (i > 1)
            fputc(',', file);
        json_string(file, argv[i]);
    }
    fputs("]}", file);
    return fclose(file);
}
