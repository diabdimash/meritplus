#!/usr/bin/env python3
"""
Setup script for Riser Suite
Helps with initial installation and verification
"""
import os
import sys
import subprocess
from pathlib import Path


def check_python_version():
    """Check if Python version is compatible"""
    print("Checking Python version...")
    version = sys.version_info
    
    if version.major < 3 or (version.major == 3 and version.minor < 9):
        print(f"❌ Python 3.9+ required, found {version.major}.{version.minor}.{version.micro}")
        return False
    
    print(f"✅ Python {version.major}.{version.minor}.{version.micro} detected")
    return True


def create_venv():
    """Create virtual environment"""
    venv_path = Path("venv")
    
    if venv_path.exists():
        print("⚠️  Virtual environment already exists")
        response = input("Recreate it? (y/n): ").lower()
        if response != 'y':
            return True
        
        print("Removing existing venv...")
        import shutil
        shutil.rmtree(venv_path)
    
    print("Creating virtual environment...")
    try:
        subprocess.run([sys.executable, "-m", "venv", "venv"], check=True)
        print("✅ Virtual environment created")
        return True
    except subprocess.CalledProcessError:
        print("❌ Failed to create virtual environment")
        return False


def install_dependencies():
    """Install required dependencies"""
    print("Installing dependencies...")
    
    # Determine pip path
    if sys.platform == "win32":
        pip_path = Path("venv/Scripts/pip")
    else:
        pip_path = Path("venv/bin/pip")
    
    if not pip_path.exists():
        print("❌ Pip not found in virtual environment")
        return False
    
    try:
        subprocess.run([str(pip_path), "install", "-r", "requirements.txt"], check=True)
        print("✅ Dependencies installed")
        return True
    except subprocess.CalledProcessError:
        print("❌ Failed to install dependencies")
        return False


def create_directories():
    """Create necessary directories"""
    print("Creating directories...")
    
    directories = [
        "outputs",
        "outputs/logs",
        "temp",
        "temp/images",
        "templates"
    ]
    
    for directory in directories:
        Path(directory).mkdir(parents=True, exist_ok=True)
    
    print("✅ Directories created")
    return True


def check_template():
    """Check if Excel template exists"""
    print("Checking for Excel template...")
    
    template_path = Path("templates/CVD Riser Joint Disposition Auto Version DA.xlsx")
    
    if template_path.exists():
        print("✅ Excel template found")
        return True
    else:
        print("⚠️  Excel template not found")
        print(f"   Please place your template at: {template_path}")
        return False


def create_env_file():
    """Create .env file if it doesn't exist"""
    env_path = Path(".env")
    
    if env_path.exists():
        print("⚠️  .env file already exists")
        return True
    
    print("Creating .env file from example...")
    
    example_path = Path(".env.example")
    if example_path.exists():
        with open(example_path, 'r') as src, open(env_path, 'w') as dst:
            dst.write(src.read())
        print("✅ .env file created")
        return True
    else:
        print("⚠️  .env.example not found, skipping")
        return True


def print_next_steps():
    """Print next steps for user"""
    print("\n" + "="*60)
    print("Setup Complete!")
    print("="*60)
    print("\nNext steps:")
    print("\n1. Activate virtual environment:")
    
    if sys.platform == "win32":
        print("   venv\\Scripts\\activate")
    else:
        print("   source venv/bin/activate")
    
    print("\n2. Place your Excel template in:")
    print("   templates/CVD Riser Joint Disposition Auto Version DA.xlsx")
    
    print("\n3. (Optional) Edit .env file to customize settings")
    
    print("\n4. Run the application:")
    print("   python main.py")
    
    print("\n5. Open your browser to:")
    print("   http://localhost:8080")
    
    print("\n" + "="*60)


def main():
    """Main setup function"""
    print("="*60)
    print("Riser Suite Setup")
    print("="*60)
    print()
    
    # Check Python version
    if not check_python_version():
        sys.exit(1)
    
    print()
    
    # Create virtual environment
    response = input("Create virtual environment? (y/n): ").lower()
    if response == 'y':
        if not create_venv():
            sys.exit(1)
        print()
        
        # Install dependencies
        response = input("Install dependencies? (y/n): ").lower()
        if response == 'y':
            if not install_dependencies():
                sys.exit(1)
    
    print()
    
    # Create directories
    create_directories()
    
    print()
    
    # Create .env file
    create_env_file()
    
    print()
    
    # Check template
    check_template()
    
    print()
    
    # Print next steps
    print_next_steps()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nSetup cancelled by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Setup failed: {e}")
        sys.exit(1)
