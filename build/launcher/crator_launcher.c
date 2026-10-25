/* Stable Win32 bootstrap: no crypto, no cleanup, one durable pointer. */
#define UNICODE
#define _UNICODE
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <string.h>
#include <wchar.h>

#define CAP 32768
#define MAX_INSTALL_ROOT 130
static wchar_t root[CAP], path[CAP];
static const char *pointer_keys[] = {"active", "previous"};
static const char *journal_keys[] = {
    "phase", "oldActive", "oldPrevious", "newActive", "version", "build", "nonce"
};

static int join(const wchar_t *relative)
{
    return swprintf_s(path, CAP, L"%s\\%s", root, relative) > 0;
}

static int plain(const wchar_t *name, int directory)
{
    DWORD attr = GetFileAttributesW(name);
    return attr != INVALID_FILE_ATTRIBUTES && !(attr & FILE_ATTRIBUTE_REPARSE_POINT)
        && !!(attr & FILE_ATTRIBUTE_DIRECTORY) == directory;
}

static void space(char **p)
{
    while (**p == ' ' || **p == '\r' || **p == '\n' || **p == '\t')
        ++*p;
}

static int take(char **p, char token)
{
    space(p);
    if (**p != token)
        return 0;
    ++*p;
    return 1;
}

static int string(char **p, char *out)
{
    int count = 0;
    if (!take(p, '"'))
        return 0;
    while (**p != '"') {
        unsigned char ch = (unsigned char)**p;
        /* All supported metadata is ASCII with no escaped strings. */
        if (ch < 32 || ch > 126 || ch == '\\' || count >= 127)
            return 0;
        out[count++] = *(*p)++;
    }
    out[count] = 0;
    ++*p;
    return 1;
}

static int read_object(const wchar_t *name, const char **keys, int count, char values[][128])
{
    char data[8193], key[128], *p = data;
    DWORD size, got, seen = 0;
    HANDLE file;
    int i, field;
    if (!join(name) || !plain(path, 0))
        return 0;
    file = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_DELETE, NULL, OPEN_EXISTING, 0, NULL);
    if (file == INVALID_HANDLE_VALUE)
        return 0;
    size = GetFileSize(file, NULL);
    i = size > 0 && size <= 8192 && ReadFile(file, data, size, &got, NULL) && got == size;
    CloseHandle(file);
    if (!i || memchr(data, 0, size))
        return 0;
    data[size] = 0;
    if (!take(&p, '{'))
        return 0;
    for (field = 0; field < count; ++field) {
        if (field && !take(&p, ','))
            return 0;
        if (!string(&p, key) || !take(&p, ':'))
            return 0;
        for (i = 0; i < count && strcmp(key, keys[i]); ++i) {}
        if (i == count || (seen & (1u << i)) || !string(&p, values[i]))
            return 0;
        seen |= 1u << i;
    }
    if (!take(&p, '}'))
        return 0;
    space(&p);
    return *p == 0;
}

static int alnum(char ch)
{
    return (ch >= '0' && ch <= '9') || (ch >= 'A' && ch <= 'Z') || (ch >= 'a' && ch <= 'z');
}

static int reference(const char *value)
{
    const char *name = value + 9, *p;
    if (strncmp(value, "versions/", 9) || !alnum(*name) || strlen(name) > 80 || strstr(name, ".."))
        return 0;
    for (p = name; *p; ++p)
        if (!alnum(*p) && *p != '.' && *p != '_' && *p != '-')
            return 0;
    return 1;
}

static int payload(const char *value, wchar_t *folder)
{
    wchar_t relative[128];
    if (!reference(value) || !join(L"versions") || !plain(path, 1))
        return 0;
    if (!MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, value, -1, relative, 128))
        return 0;
    if (!join(relative) || !plain(path, 1) || wcscpy_s(folder, CAP, path))
        return 0;
    if (swprintf_s(path, CAP, L"%s\\CRATOR.exe", folder) < 0 || !plain(path, 0))
        return 0;
    return 1;
}

static int replace(const wchar_t *name, const char *bytes)
{
    wchar_t target[CAP], temporary[CAP];
    DWORD written, length = (DWORD)strlen(bytes);
    HANDLE file;
    int ok;
    if (!join(name) || wcscpy_s(target, CAP, path)
        || swprintf_s(temporary, CAP, L"%s.%lu.tmp", target, GetCurrentProcessId()) < 0)
        return 0;
    file = CreateFileW(temporary, GENERIC_WRITE, 0, NULL, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, NULL);
    if (file == INVALID_HANDLE_VALUE)
        return 0;
    ok = WriteFile(file, bytes, length, &written, NULL) && written == length && FlushFileBuffers(file);
    CloseHandle(file);
    return ok && MoveFileExW(temporary, target, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH);
}

static int recover(void)
{
    char journal[7][128], bytes[2048];
    wchar_t folder[CAP];
    int i;
    if (!join(L"update-state.json"))
        return 0;
    if (GetFileAttributesW(path) == INVALID_FILE_ATTRIBUTES)
        return GetLastError() == ERROR_FILE_NOT_FOUND;
    if (!read_object(L"update-state.json", journal_keys, 7, journal))
        return 0;
    if (!reference(journal[1]) || !reference(journal[2]) || !reference(journal[3]))
        return 0;
    if (!alnum(journal[5][0]) || strlen(journal[5]) > 80 || strstr(journal[5], "..") || strlen(journal[6]) != 32)
        return 0;
    for (i = 0; journal[5][i]; ++i)
        if (!alnum(journal[5][i]) && !strchr("._-", journal[5][i]))
            return 0;
    for (i = 0; journal[6][i]; ++i)
        if (!strchr("0123456789abcdef", journal[6][i]))
            return 0;
    {
        int dots = 0, digits = 0;
        for (i = 0; journal[4][i]; ++i) {
            if (journal[4][i] == '.' && digits) {
                ++dots;
                digits = 0;
            } else if (journal[4][i] >= '0' && journal[4][i] <= '9')
                ++digits;
            else
                return 0;
        }
        if (dots != 2 || !digits)
            return 0;
    }
    if (!strcmp(journal[0], "committed") || !strcmp(journal[0], "rolled_back"))
        return 1;
    if (strcmp(journal[0], "prepared") && strcmp(journal[0], "waiting")
        && strcmp(journal[0], "switched") && strcmp(journal[0], "started"))
        return 0;
    /* Only the old active version must exist; the old previous one is a rollback target that may
       have been deleted to free space (inspection U2). Its reference was checked above. */
    if (!payload(journal[1], folder))
        return 0;
    if (sprintf_s(bytes, sizeof(bytes), "{\"active\":\"%s\",\"previous\":\"%s\"}\n", journal[1], journal[2]) < 0
        || !replace(L"current.json", bytes))
        return 0;
    strcpy_s(journal[0], sizeof(journal[0]), "rolled_back");
    strcpy_s(bytes, sizeof(bytes), "{");
    for (i = 0; i < 7; ++i) {
        char item[200];
        if (sprintf_s(item, sizeof(item), "%s\"%s\":\"%s\"", i ? "," : "", journal_keys[i], journal[i]) < 0
            || strcat_s(bytes, sizeof(bytes), item))
            return 0;
    }
    if (strcat_s(bytes, sizeof(bytes), "}\n"))
        return 0;
    return replace(L"update-state.json", bytes);
}

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR arguments, int show)
{
    wchar_t folder[CAP], *tail, *command, *slash;
    char pointer[2][128];
    STARTUPINFOW startup = {sizeof(startup)};
    PROCESS_INFORMATION process = {0};
    HANDLE lock;
    DWORD length, error, start = GetTickCount();
    int ok, told = 0;
    (void)instance;
    (void)previous;
    (void)arguments;
    (void)show;
    length = GetModuleFileNameW(NULL, root, CAP);
    if (!length || length >= CAP || !(slash = wcsrchr(root, L'\\')))
        goto failed;
    *slash = 0;
    if (wcslen(root) > MAX_INSTALL_ROOT) {
        MessageBoxW(NULL,
            L"CRATOR is installed in a folder with a very long path, so Windows cannot open all of its files. "
            L"Please reinstall CRATOR and keep the folder the installer suggests.",
            L"CRATOR", MB_OK | MB_ICONERROR);
        return 1;
    }
    if (!plain(root, 1) || !join(L"update.lock"))
        goto failed;
    if (GetFileAttributesW(path) != INVALID_FILE_ATTRIBUTES && !plain(path, 0))
        goto failed;
    do {
        lock = CreateFileW(path, GENERIC_READ | GENERIC_WRITE, 0, NULL, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
        if (lock != INVALID_HANDLE_VALUE)
            break;
        error = GetLastError();
        /* A per-PC install is read-only for staff: IT updates it with the installer, so there is
           no in-app transaction to recover. Start without the lock. */
        if (error == ERROR_ACCESS_DENIED)
            break;
        if (error != ERROR_SHARING_VIOLATION)
            goto failed;
        /* A sharing violation means a running CRATOR holds the lock: an in-app update copies,
           verifies and restarts for several minutes. Wait for it instead of asking for a
           reinstall, and after a minute say once what is happening (inspection U4). */
        if (!told && GetTickCount() - start > 60000) {
            told = 1;
            if (MessageBoxW(NULL,
                    L"CRATOR is installing an update. This can take a few minutes, and CRATOR opens when it is finished.\n\n"
                    L"Click OK to keep waiting, or Cancel to stop.",
                    L"CRATOR", MB_OKCANCEL | MB_ICONINFORMATION) != IDOK)
                return 0;
        }
        Sleep(100); /* A live updater owns recovery and may already be starting the candidate. */
    } while (1);
    /* Only the active version must exist: the previous one is a rollback target that a user,
       Disk Cleanup or IT may delete to free space (inspection U2). Its reference must still be
       well formed. payload() of the active version runs last: it leaves its path in `path`. */
    ok = (lock == INVALID_HANDLE_VALUE || recover()) && read_object(L"current.json", pointer_keys, 2, pointer)
        && reference(pointer[1]) && payload(pointer[0], folder);
    if (!ok) {
        if (lock != INVALID_HANDLE_VALUE)
            CloseHandle(lock);
        goto failed;
    }
    tail = GetCommandLineW();
    while (*tail == L' ' || *tail == L'\t')
        ++tail;
    if (*tail == L'"') {
        ++tail;
        while (*tail && *tail != L'"')
            ++tail;
        if (*tail)
            ++tail;
    } else {
        while (*tail && *tail != L' ' && *tail != L'\t')
            ++tail;
    }
    command = HeapAlloc(GetProcessHeap(), 0, (wcslen(path) + wcslen(tail) + 3) * sizeof(wchar_t));
    ok = command && swprintf_s(command, wcslen(path) + wcslen(tail) + 3, L"\"%s\"%s", path, tail) > 0
        && CreateProcessW(path, command, NULL, NULL, FALSE, CREATE_NO_WINDOW, NULL, folder, &startup, &process);
    HeapFree(GetProcessHeap(), 0, command);
    if (lock != INVALID_HANDLE_VALUE)
        CloseHandle(lock);
    if (!ok)
        goto failed;
    CloseHandle(process.hThread);
    CloseHandle(process.hProcess);
    return 0;
failed:
    MessageBoxW(NULL, L"CRATOR could not start. Please reinstall CRATOR from the website.", L"CRATOR", MB_OK | MB_ICONERROR);
    return 1;
}
