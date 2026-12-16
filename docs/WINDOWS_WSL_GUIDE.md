# How to Open Epstein Batch 2 (DataSets 9-12) in Windows

Because your drives (`sda` NVMe and `sdc` LUKS-encrypted 13TB HDD) are Linux `ext4` volumes, Windows File Explorer cannot read them directly without **WSL2** (Windows Subsystem for Linux).

## Option 1: Open in Windows via WSL2 (Recommended — Free & Built Into Windows 11/10)
1. Open **PowerShell as Administrator** in Windows and check your physical drive numbers:
   ```powershell
   GET-CimInstance -query "SELECT * from Win32_DiskDrive"
   ```
2. Mount your Linux NVMe (`sda`) and 13TB LUKS drive (`sdc`) into WSL2:
   ```powershell
   wsl --mount \\.\PHYSICALDRIVE0 --partition 3 --bare
   wsl --mount \\.\PHYSICALDRIVE2 --bare
   ```
3. Open your **Ubuntu / WSL** terminal in Windows and unlock + mount both drives:
   ```bash
   sudo mkdir -p /mnt/linux_root /mnt/hdd2
   sudo mount /dev/mapper/ubuntu--vg-ubuntu--lv /mnt/linux_root
   sudo cryptsetup luksOpen /dev/sdd1 cryptmedia
   sudo mount /dev/mapper/cryptmedia /mnt/hdd2
   ```
4. Launch the Evidence Board & Reader:
   ```bash
   cd /mnt/linux_root/home/<username>/projects/01_active/epstein_batch2
   ./START_ALL_BATCH2.sh
   ```
5. Open **`http://localhost:8515`** (Evidence Board) and **`http://localhost:8516`** (Archive Reader) in your Windows browser (Chrome, Edge, or Firefox)!

## Option 2: Native Windows Without WSL
- Install **Linux File Systems for Windows by Paragon Software** (or **Ext2Fsd**) to assign a Windows drive letter (`D:` / `E:`) to your `ext4` partition, then double-click **`RUN_ALL_BATCH2.bat`**.
