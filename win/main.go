// VoxLeaf Windows x64 desktop bootstrap. Build with the adjacent build.py.
package main

import (
	"crypto/rand"
	"encoding/hex"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"unsafe"
)

var kernel = syscall.NewLazyDLL("kernel32.dll")
var join = filepath.Join

func message(s string) {
	title, _ := syscall.UTF16PtrFromString("VoxLeaf")
	body, _ := syscall.UTF16PtrFromString(s)
	syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW").Call(0, uintptr(unsafe.Pointer(body)), uintptr(unsafe.Pointer(title)), 0x10)
}
func exists(path string) bool { i, e := os.Stat(path); return e == nil && i.Size() > 0 }
func locations(base string) (string, string, error) {
	chosen := join(base, "VoxLeaf-locations.txt")
	install, library := base, base
	if raw, err := os.ReadFile(chosen); err == nil {
		paths := strings.Split(strings.TrimSpace(string(raw)), "\n")
		if len(paths) != 2 || !filepath.IsAbs(paths[0]) || !filepath.IsAbs(paths[1]) {
			return "", "", fmt.Errorf("Invalid locations file: %s", chosen)
		}
		install, library = paths[0], paths[1]
	}
	down, _, _ := syscall.NewLazyDLL("user32.dll").NewProc("GetAsyncKeyState").Call(0x10)
	if down&0x8000 != 0 {
		picker := join(os.Getenv("SystemRoot"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
		for index, target := range []*string{&install, &library} {
			label := []string{"Choose the parent folder for VoxLeafDesktop. Cancel keeps the current location.", "Choose the parent folder for VoxLeaf data. A different location opens a separate library. Existing files will not be moved. Cancel keeps current."}[index]
			cmd := exec.Command(picker, "-NoProfile", "-STA", "-Command", "[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false);Add-Type -AssemblyName System.Windows.Forms; $d=New-Object Windows.Forms.FolderBrowserDialog;$d.Description='"+label+"';if($d.ShowDialog() -eq 'OK'){[Console]::Write($d.SelectedPath)}")
			cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true}
			raw, err := cmd.Output()
			if err != nil {
				return "", "", err
			}
			if p := string(raw); p != "" {
				if !filepath.IsAbs(p) || strings.HasPrefix(p, `\\`) {
					return "", "", fmt.Errorf("Select a local folder.")
				}
				*target = p
			}
		}
		if err := os.WriteFile(chosen, []byte(install+"\n"+library), 0600); err != nil {
			return "", "", err
		}
	}
	for _, path := range []string{install, library} {
		if info, err := os.Stat(path); err != nil || !info.IsDir() {
			return "", "", fmt.Errorf("Connect the drive with %s or hold Shift while starting to select folders.", path)
		}
	}
	return install, library, nil
}

func start() error {
	base, e := os.UserCacheDir()
	if e != nil {
		return e
	}
	install, library, e := locations(base)
	if e != nil {
		return e
	}
	runtimeDir := join(install, "VoxLeafDesktop", "lean-1")
	root := join(runtimeDir, release)
	if st, err := os.Lstat(root); err == nil && (!st.IsDir() || st.Mode()&os.ModeSymlink != 0) {
		return fmt.Errorf("Unexpected Studio folder.")
	}
	data := os.Getenv("VOXLEAF_DATA_DIR")
	if data == "" {
		data = join(library, "VoxLeaf")
	}
	data, e = filepath.Abs(data)
	if e != nil {
		return e
	}
	if e = os.MkdirAll(root, 0700); e != nil {
		return e
	}
	if e = os.Chdir(root); e != nil {
		return e
	}
	for _, v := range []string{"PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV"} {
		os.Unsetenv(v)
	}
	os.Setenv("PYTHONNOUSERSITE", "1")
	os.Setenv("APP_ENV", "desktop")
	os.Setenv("DATA_DIR", data)
	os.Setenv("ENABLE_GOOGLE_CLOUD", "false")
	os.Setenv("UV_PYTHON_INSTALL_DIR", join(runtimeDir, "python"))
	os.Setenv("UV_HTTP_TIMEOUT", "300")
	os.Setenv("PYTHONUTF8", "1")
	uv := join(root, "uv.exe")
	py := join(runtimeDir, "env", "Scripts", "python.exe")
	pyw := join(runtimeDir, "env", "Scripts", "pythonw.exe")
	ready := join(root, "installed")
	models := os.Getenv("LOCAL_SPEECH_MODEL_DIR")
	if models == "" {
		models = join(data, "models")
	}
	ok := true
	for _, n := range []string{"kokoro-v1.0.onnx", "voices-v1.0.bin", "whisper-base/model.bin", "whisper-base/config.json", "whisper-base/tokenizer.json", "whisper-base/vocabulary.txt"} {
		ok = ok && exists(join(models, n))
	}
	ok = ok && matchesBundle(root)
	if !installed(root) || !exists(pyw) || !exists(py) || !ok {
		lock, err := os.OpenFile(join(runtimeDir, ".setup"), os.O_CREATE|os.O_RDWR, 0600)
		if err != nil {
			return err
		}
		defer lock.Close()
		var ov syscall.Overlapped
		r, _, _ := kernel.NewProc("LockFileEx").Call(lock.Fd(), 3, 0, 1, 0, uintptr(unsafe.Pointer(&ov)))
		if r == 0 {
			return fmt.Errorf("Setup is already running. Please wait for it to finish.")
		}
		kernel.NewProc("AllocConsole").Call()
		console, err := os.OpenFile("CONOUT$", os.O_WRONLY, 0)
		if err != nil {
			return err
		}
		defer console.Close()
		log, err := os.Create("setup.log")
		if err != nil {
			return err
		}
		defer log.Close()
		out := io.MultiWriter(log, console)
		run := func(label, exe string, args ...string) error {
			fmt.Fprintln(out, label)
			c := exec.Command(exe, args...)
			c.Stdout = out
			c.Stderr = out
			if er := c.Run(); er != nil {
				return fmt.Errorf("%s failed (%v). Check internet and free disk space, then reopen VoxLeaf.\nLog: %s", label, er, join(root, "setup.log"))
			}
			return nil
		}
		fmt.Fprintln(out, "Checking VoxLeaf Studio 1.4.6 files. Keep this window open. Missing components will be installed.")
		if e = repairBundle(root); e != nil {
			return e
		}
		if !exists(pyw) || !exists(py) || exec.Command(py, "-c", "import sys").Run() != nil {
			if e = run("Installing private Python", uv, "--no-config", "venv", "--managed-python", "--python", "3.12", "--clear", join(runtimeDir, "env")); e != nil {
				return e
			}
		}
		args := []string{"--no-config", "pip", "install", "--python", py, "--only-binary", ":all:", "-r", "windows.lock"}
		if er := run("Checking installed packages and local cache", uv, append([]string{"--offline"}, args...)...); er != nil {
			if e = run("Installing missing packages", uv, args...); e != nil {
				return e
			}
		}
		if e = run("Checking desktop libraries", py, "-c", "import kokoro_onnx, faster_whisper, PySide6.QtWebEngineWidgets, voxleaf.desktop, fastapi, uvicorn"); e != nil {
			return e
		}
		if e = run("Checking offline voices and recognition", py, "-u", "scripts/download-local-models.py"); e != nil {
			return e
		}
		if !matchesBundle(root) {
			return fmt.Errorf("Studio 1.4.6 file verification failed. Close VoxLeaf and retry.")
		}
		if e = os.WriteFile(ready, []byte(release), 0600); e != nil {
			return e
		}
		lock.Close()
		log.Close()
		console.Close()
		kernel.NewProc("FreeConsole").Call()
	}
	c := exec.Command(pyw, "-B", "-m", "voxleaf.desktop", "--data-dir", data)
	c.Dir = root
	var secret [24]byte
	if _, e = rand.Read(secret[:]); e != nil {
		return e
	}
	key := hex.EncodeToString(secret[:])
	launcher, _ := os.Executable()
	c.Env = append(os.Environ(), "VOXLEAF_REMOVE_KEY="+key, "VOXLEAF_MANAGED=yes", "VOXLEAF_LAUNCHER="+launcher, fmt.Sprintf("VOXLEAF_LAUNCHER_PID=%d", os.Getpid()))
	if len(os.Args) > 1 && os.Args[1] == "--minimized" {
		c.Args = append(c.Args, "--minimized")
	}
	if e = c.Run(); e != nil {
		if status, ok := e.(*exec.ExitError); ok && status.ExitCode() == 73 {
			if e = os.Chdir(base); e != nil {
				return e
			}
			if e = uninstall(root, data, models, key); e != nil {
				return e
			}
			title, _ := syscall.UTF16PtrFromString("VoxLeaf")
			text, _ := syscall.UTF16PtrFromString("VoxLeaf was uninstalled. Your library and AI models were kept. You can delete the downloaded installer.")
			syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW").Call(0, uintptr(unsafe.Pointer(text)), uintptr(unsafe.Pointer(title)), 0x40)
			return nil
		}
		return fmt.Errorf("VoxLeaf closed with %v. Check %s", e, join(data, "desktop.log"))
	}
	return nil
}
func main() {
	if e := start(); e != nil {
		message(e.Error())
		os.Exit(1)
	}
}
