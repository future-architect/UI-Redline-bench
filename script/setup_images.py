import shutil
from pathlib import Path

def setup_images():
    base_dir = Path(__file__).parent.parent
    categories = ['news', 'onlinestore', 'portfolio']
    frameworks = ['vanilla', 'bootstrap', 'tailwind']
    for cat in categories:
        for fw in frameworks:
            fw_path = base_dir / 'data' / cat / fw
            if not fw_path.exists():
                continue
            src_images = fw_path / 'src' / 'images'            
            if not src_images.exists():
                print(f"Skipping: {src_images} (Not found)")
                continue
            ref_dirs = [d for d in fw_path.iterdir() if d.is_dir() and d.name.startswith('ref_')]
            for target_ref in ref_dirs:
                dest_path = target_ref / 'images'
                try:
                    if dest_path.exists():
                        shutil.rmtree(dest_path)
                    shutil.copytree(src_images, dest_path)
                    print(f"Successfully copied to: {dest_path}")
                except Exception as e:
                    print(f"Error copying to {dest_path}: {e}")

if __name__ == "__main__":
    setup_images()
    print("Setup complete!")