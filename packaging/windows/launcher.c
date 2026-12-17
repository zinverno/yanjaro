#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <wchar.h>

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR command, int show) {
    wchar_t exe[32768], root[32768];
    DWORD size = GetModuleFileNameW(NULL, exe, ARRAYSIZE(exe));
    if (!size || size >= ARRAYSIZE(exe)) return 1;
    wcscpy(root, exe);
    *wcsrchr(root, L'\\') = 0;
    if (!SetCurrentDirectoryW(root) ||
        !SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_DEFAULT_DIRS)) return 1;
    HMODULE python = LoadLibraryExW(L"python313.dll", NULL,
        LOAD_LIBRARY_SEARCH_APPLICATION_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32);
    typedef int (*Entry)(int, wchar_t **);
    Entry run = python ? (Entry)GetProcAddress(python, "Py_Main") : NULL;
    wchar_t *args[] = {exe, L"-I", L"-B", L"-X", L"utf8", L"-m", L"yanjaro", L"--my-music", NULL};
    if (run && !run(8, args)) return 0;
    MessageBoxW(NULL, L"Не удалось запустить Sareo. Проверьте установку приложения и доступ к профилю.",
                L"Sareo", MB_ICONERROR);
    return 1;
}
