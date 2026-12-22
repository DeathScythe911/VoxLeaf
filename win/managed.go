package main

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"time"
)

const release = "studio-1.4.2"

func installed(root string) bool {
	b, err := os.ReadFile(filepath.Join(root, "installed"))
	return err == nil && string(b) == release
}

func uninstall(root, data, models, key string) error {
	// Only operate on the managed runtime. Never follow the user's data paths.
	path := filepath.Join
	b, e := os.ReadFile(path(root, ".remove-confirmed"))
	if key == "" || e != nil || string(b) != key || !installed(root) || filepath.Base(root) != release || filepath.Base(filepath.Dir(root)) != "lean-1" || filepath.Base(filepath.Dir(filepath.Dir(root))) != "VoxLeafDesktop" {
		return fmt.Errorf("Uninstall confirmation missing. No changes made.")
	}
	for _, p := range []string{root, filepath.Dir(root), filepath.Dir(filepath.Dir(root))} {
		st, err := os.Lstat(p)
		if err != nil || !st.IsDir() || st.Mode()&os.ModeSymlink != 0 {
			return fmt.Errorf("Unexpected installation folder. No changes made.")
		}
	}
	for _, p := range []string{data, models} {
		resolved, err := filepath.EvalSymlinks(p)
		if err != nil {
			return fmt.Errorf("Unable to verify the library path. No changes made.")
		}
		for _, candidate := range []string{p, resolved} {
			full, err := filepath.Abs(candidate)
			if err != nil || strings.HasPrefix(strings.ToLower(full)+string(os.PathSeparator), strings.ToLower(root)+string(os.PathSeparator)) {
				return fmt.Errorf("Private files inside the app directory. Uninstall cancelled.")
			}
		}
	}
	for _, name := range []string{"voxleaf/__pycache__", "scripts/__pycache__"} {
		parent := filepath.Dir(path(root, name))
		if st, err := os.Lstat(parent); err != nil || !st.IsDir() || st.Mode()&os.ModeSymlink != 0 {
			return fmt.Errorf("Unexpected application directory.")
		}
		for n := 0; n < 6; n++ {
			e = os.RemoveAll(path(root, name))
			if e == nil {
				break
			}
			time.Sleep(500 * time.Millisecond)
		}
		if e != nil {
			return e
		}
	}
	for _, name := range []string{"static", "scripts", "voxleaf"} {
		st, err := os.Lstat(path(root, name))
		if err != nil || !st.IsDir() || st.Mode()&os.ModeSymlink != 0 {
			return fmt.Errorf("Unexpected application directory.")
		}
	}
	for _, name := range append(payloadFiles(), ".remove-confirmed", "installed", "setup.log", ".setup") {
		if !filepath.IsLocal(name) {
			return fmt.Errorf("Unexpected application filename.")
		}
		if e = os.Remove(path(root, name)); e != nil && !os.IsNotExist(e) {
			return e
		}
	}
	for _, name := range []string{"static", "scripts", "voxleaf", "."} {
		os.Remove(path(root, name))
	}
	return nil
}
