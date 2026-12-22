package main

import (
	"archive/zip"
	"bytes"
	_ "embed"
	"fmt"
	"io"
	"os"
	"path/filepath"
)

//go:embed payload.zip
var bundle []byte

func payloadFiles() []string {
	z, _ := zip.NewReader(bytes.NewReader(bundle), int64(len(bundle)))
	var names []string
	for _, f := range z.File {
		names = append(names, f.Name)
	}
	return names
}
func matchesBundle(root string) bool { return checkBundle(root, false) == nil }
func repairBundle(root string) error { return checkBundle(root, true) }
func checkBundle(root string, repair bool) error {
	z, err := zip.NewReader(bytes.NewReader(bundle), int64(len(bundle)))
	if err != nil {
		return err
	}
	for _, f := range z.File {
		if !filepath.IsLocal(f.Name) {
			return fmt.Errorf("Invalid embedded file")
		}
		path := filepath.Join(root, f.Name)
		parent := filepath.Dir(path)
		if repair {
			if err = os.MkdirAll(parent, 0700); err != nil {
				return err
			}
		}
		dir, err := os.Lstat(parent)
		if err != nil || !dir.IsDir() || dir.Mode()&os.ModeSymlink != 0 {
			return fmt.Errorf("Unexpected folder %s", parent)
		}
		src, err := f.Open()
		if err != nil {
			return err
		}
		expected, err := io.ReadAll(src)
		src.Close()
		if err != nil {
			return err
		}
		st, err := os.Lstat(path)
		if err == nil {
			if !st.Mode().IsRegular() {
				return fmt.Errorf("Unexpected installed file %s", path)
			}
			if st.Size() == int64(len(expected)) {
				b, e := os.ReadFile(path)
				if e == nil && bytes.Equal(b, expected) {
					continue
				}
			}
		}
		if !repair {
			return fmt.Errorf("Outdated file %s", path)
		}
		tmp, err := os.CreateTemp(parent, ".repair-")
		if err != nil {
			return err
		}
		_, err = tmp.Write(expected)
		ce := tmp.Close()
		if err == nil {
			err = ce
		}
		if err == nil {
			err = os.Rename(tmp.Name(), path)
		}
		if err != nil {
			os.Remove(tmp.Name())
			return err
		}
	}
	return nil
}
