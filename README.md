[English](README.md) | [Nederlands](README.nl.md)

# MicroPiHQ

A software package for using the HQ Camera with a Raspberry Pi, specifically for microscopy and macro photography. Its purpose is to take and save photographs, with video supported for the live preview. It includes software-based HDR, white balance and exposure controls. Thanks to the web interface, the Pi can be used headless. Installation is straightforward with a single script.

This is a new version of Microscope-Picam, now based on libcamera and Picamera2.

<a href="pictures/scherm-1.jpg">
  <img src="pictures/scherm-1.jpg" width="650" alt="Camera interface">
</a>

*The user interface*

# Technical

The Pi and camera are connected via C-mount to the microscope's reduction lens or an objective. Communication is over Wi-Fi. The Pi only needs a power cable. The software works on a Pi 3B or newer and has been tested on the Pi 3B+ and Pi 4. A small web server runs on the Pi, allowing the camera to be controlled through a browser on the network. The software is intended for local use only, so there is no access protection. Anyone who can reach the Pi over the network can use the software.

The easiest way to access the files on the Pi is through an SFTP connection. Of course, it is also possible to enable the Pi's desktop or use the terminal.

<a href="pictures/verbinding.jpg">
  <img src="pictures/verbinding.jpg" width="650" alt="Camera mount">
</a>

*The C-mount connection to the reduction lens. The standard acrylic plate was used so that the camera and Pi form a single unit.*

# Installation

Installation assumes that the latest version of Trixie is installed on the SD card. This can be either the Lite version or the desktop version, although the latter quickly becomes too demanding for a Pi 3B+. The HQ Camera must also be connected and tested using rpicam-still:

*rpicam-still --output test.jpg*

Download the ZIP file (MicroPiHQ.zip) from the latest release (in the right-hand column on GitHub), extract it into a directory on the Pi, and run the *install.sh* script. The installation is checked at the end. If you encounter problems, run *check-installation.sh*, which checks whether all required components are available.

Photographs are stored in the photos directory inside the installation. I have deliberately not made this configurable, to keep things as straightforward as possible.

*The camera can be accessed at: http://address-of-the-Pi:8000*

The device accessing the camera must be able to reach the Pi on port 8000.

The installation script installs a service so that the web server starts when the Pi boots. If this is not wanted, it can be disabled with *disable-autostart.sh* and enabled again with *enable-autostart.sh*. There are also separate start and stop scripts for controlling the web server.

Before removing the software, first run *uninstall.sh*. The directory can then be deleted. Software packages installed during installation are not removed by *uninstall.sh*.

To upgrade, download the new version, extract it over the existing installation, and run *install.sh* again.

<a href="pictures/inbedrijf.jpg">
  <img src="pictures/inbedrijf.jpg" width="650" alt="Camera in operation">
</a>

*The ideal setup: a Raspberry Pi and HQ Camera mounted on the microscope, connected by only a thin USB power cable. Control the camera from a tablet or another device with a web browser, and process the photographs later on a desktop computer. Because the camera and Pi weigh very little, they can be mounted securely on the microscope. The shutter release and other controls are on the tablet, so using them does not introduce vibrations into the image.*

# Features

**Regular photographs**

**Standard bracketed exposures**: either three frames at -1.5 EV, 0 and +1.5 EV, or five frames at -3 EV, -1.5 EV, 0, +1.5 EV and +3 EV. The step size can be changed in .env.local.

**Manual focus stacks**. Once enabled, the frame number increases automatically after every shot, while the YYMMDD-HHMMSS part of the filename remains unchanged across all frames.

A separate **post-processing script** to batch-process HDR brackets and focus-stack photographs automatically. This can be done on another computer. The scripts only run on Linux.

**Field of View** (manual entry or calibration in Liveview)

**Automatic exposure** (with or without compensation) has two modes: either both analogue gain and shutter speed vary automatically, or only the shutter speed varies while the gain stays fixed at a low value (2×). The latter reduces noise. Automatic exposure in the preview is limited to a maximum shutter speed of 120 ms.

**Manual exposure**. Set the gain, shutter speed and frame rate manually. The shutter speed must be compatible with the selected frame rate.

**Saturation adjustment**

**Contrast adjustment**. Defaults to 1.00×, adjustable from 0.80× to 1.25× in small steps. Use the histogram to check that detail is preserved in the shadows and highlights. Set `CONTRAST_FACTOR` in `.env.local` to change the range. The setting applies to the preview and photographs.

**Histogram**

**White balance**. Can be automatic or manual. Experience shows that manual white balance is almost always necessary for microscopy. The SetWB button equalises the intensities of green, red and blue. Place a white surface in front of the camera to establish the correct white balance. The **red and blue gain factors** can also be adjusted.

**Full-screen Liveview**: full-screen live preview.

**Field of View settings**

**Distance and angle measurements (in Liveview). Determine the ratio between two lengths.**

**Exporting measurements and scale bars**: a transparent PNG is exported that can be combined with a photograph.

At the top left there is a Files tab. This is a very **basic file browser** for opening JPEG images in a new browser tab, from which they can be downloaded. The software assumes that the photos directory will normally be accessed through a terminal or SFTP. SFTP requires SSH to be enabled on the Pi.

There is also a **Last Photo** tab, showing all images / brackets from the most recent shot to give an impression of the result.

Finally, the **"Stop Pi"** tab sends the Pi a shutdown signal, disconnecting the camera.

At the top right there is a **language selector**: NL or EN.

<a href="pictures/scherm-3.jpg">
  <img src="pictures/scherm-3.jpg" width="650" alt="Camera tab">
</a>

*The tab showing the most recently taken photographs*

# Filenames

Since many files are created, the naming scheme is strict.

## Single captures

Filename: YYMMDD-HHMMSS-[entered name].jpg

## Bracket files (HDR)

Filename: YYMMDD-HHMMSS-[entered name]-AEB-[stops].jpg

Files can be processed using *mertens.sh* and/or *mertensall.sh*.

<a href="pictures/dynosaurus.jpg">
  <img src="pictures/dynosaurus.jpg" width="650" alt="Dinosaur bone">
</a>

*Photograph of a dinosaur bone*

## Stacking frames

Filename: YYMMDD-HHMMSS-[frame number]-[entered name]-[AEB-[stops]].jpg

## Measurements

File containing scale bars, FOV and length measurements (if present). Filename: YYMMDD-HHMMSS-[entered name]-overlay.png

Files can be processed using *./overlay.sh [filename]*.

# Post-processing files (Linux-only scripts)

## Brackets (HDR)

For the best results, photographs will usually need to be post-processed individually. A script called *mertens.sh* is included in the photos directory. It uses default settings to generate an initial processed set of photographs. Usage: `./mertens.sh YYMMDD-HHMMSS`. AEB brackets are processed using enfuse and magick. This generates YYMMDD-HHMMSS-[entered name].jpg, as well as a .tif file for possible further processing and a contrast-enhanced file, YYMMDD-HHMMSS-[entered name]-contrast.jpg. The latter can sometimes cause substantial colour shifts, although sometimes it works out perfectly.

## Stacks

For stacking frames, a directory named YYMMDD-HHMMSS-focusstack is created. A .tif file is generated for each frame if brackets were used, or a .jpg file for single photographs. These files can then be processed further in focus-stacking software.

## Processing an entire directory of brackets and stacks at once

To process every set in a directory, use *mertensall.sh*. Run `./mertensall.sh` from the photos directory, or specify a different directory with `./mertensall.sh /path/to/photos`. The script finds every unique YYMMDD-HHMMSS series containing AEB brackets or focus-stack frames and calls *mertens.sh* once per series. Ordinary single photographs are skipped. Running it again regenerates the processed results; the original photographs are preserved.

## Adding measurements and lines

To add measurements, lines and text (if present), use *./overlay.sh [full filename]* in the photos directory. The script creates `[filename]-measured.jpg` (JPEG quality 90) without resizing the original image. A specific overlay can also be supplied explicitly: `./overlay.sh [image filename].tif [overlay filename]-overlay.png`. The script requires ImageMagick 7 (`magick`) and refuses to overwrite an existing output file. Apply the measurement overlay only after any HDR and focus-stack processing.

# Points to note

## Preview resolution

The preview defaults to high resolution (1600 × 1200). For slow network connections or when the Raspberry Pi is busy, the preview can be switched to low resolution (800 × 600).

## Exposure

The Pi has two exposure settings: shutter speed in milliseconds and analogue gain as a multiplication factor. On the IMX477, the noise difference between 1× and 2× gain is very small. Since microscope subjects generally do not move, longer exposures are not a problem. In practice, it is best to start with fully automatic exposure, then switch to Auto 2×: shutter speed remains automatic while gain is fixed at 2×. Set AU_FIXED_GAIN in .env.local to change that value; the button label follows it. At 15 fps, the shutter speed may approach its maximum limit (approximately 65 ms), leaving the image too dark. In automatic exposure mode, the system then switches to 5 fps. The shutter speed can then increase to a maximum of 120 ms. (If the shutter speed falls below 55 ms in automatic exposure mode, the system switches back to 15 fps.)

Still too dark? Switch to manual exposure, set the shutter speed yourself and, if necessary, change the frame rate to 2 or 1 fps. Of course, fully automatic exposure can also be used throughout, but noise may increase. Pay attention to the camera settling time described below!

## Field of view

FOV is the physical width of the entire camera image. It is stored in the EXIF metadata and used for measurements and scale bars. The *mertens.sh* script copies this value to the generated images.

To calibrate the FOV in the full-screen Liveview, switch **Cal** on, position the green line over a known distance (for example on a stage micrometer), and enter that distance and its unit. The calculated FOV is displayed. Switch **Cal** off to apply a valid result to the existing FOV field. The green line disappears and is neither stored nor exported. The red and blue measurement lines remain unchanged. Click the cross next to **Cal** to cancel calibration. Without a valid distance, the previous FOV is also retained.

## Measurements and export

Two lines can be drawn in the full-screen Liveview. Taking a photograph with measurement lines, an entered FOV and/or text automatically creates one separate `-overlay.png` file, including for an HDR series. The photograph itself is not modified. After processing, the overlay can be combined with the photograph using *'./overlay.sh'*. The image dimensions must not have been changed in the meantime.

## White balance

White balance is best set by placing a white surface in front of the camera, using the lighting intended for the photographs. Then click SetWB. White balance switches to manual. Usually the image will not be completely white yet. Use the fine adjustment for blue and red to bring all three colour curves together in the histogram.

## Camera settling after changes

After changing exposure, white balance, saturation or contrast, the Pi may need some time (from a few seconds to around eight seconds) to settle into the new settings. This is normal behaviour for the Pi, so give it time. It is especially noticeable with fixed-gain Auto, manual exposure with low gain, or long shutter speeds. Just let the Pi settle!

## High PING values

The displayed ping is an application-level connection test. It is normally between 10 and 30 ms. Much longer ping times (>100 ms) usually indicate a problem on the Pi: too many background processes (such as a graphical desktop on a 3B+) or an unstable power supply (flashing red LED). The solution is to switch (temporarily) to low resolution (button at the top right of the Camera view).

# GitHub pull requests and issues

Issues can be submitted. They are handled on an irregular basis.

I do not accept pull requests. In this age of AI, I resolve issues myself to retain control. After all, this software opens a web server somewhere on a network, which means I would need to review every pull request to make sure it does not contain a backdoor. Usually that will not be the case. So, if there is a problem, please submit an issue.

**License:** [GNU AGPL v3](LICENSE). External code contributions and pull requests are not accepted.

# Background

I am a gemologist and a software developer. Because I have several microscopes, I was looking for a way to equip each of them with a lightweight camera. Support for HDR and focus stacks was also essential. The Pi + HQ hardware is more flexible and lighter than a DSLR. Since I have four Pi/HQ setups, each microscope has its own permanent installation. I could not find a package for the Pi that offered the features I wanted. Five years ago I built something similar, but its drivers are no longer supported by the new OS. In 2021 I programmed everything myself; this 2026 package was vibe-coded in enjoyable collaboration with ChatGPT 5.6 Sol.

## Effect of HDR

<a href="pictures/hanger-tektiet-contrast.jpg">
  <img src="pictures/hanger-tektiet-contrast.jpg" width="650" alt="Tektite pendant">
</a>

*Photograph of tektite based on five bracketed exposures*

<a href="pictures/hanger-tektiet-AEB-0.jpg">
  <img src="pictures/hanger-tektiet-AEB-0.jpg" width="650" alt="Tektite pendant">
</a>

*The same photograph, but as a single exposure. Much less detail is visible in the black areas.*

## Effect of an overlay with measurements

After processing with mertens, this photograph was combined with the overlay. In this case, there are no measurement lines or text; only the FOV information has been added. (It shows a detail of a shell cameo.)

<a href="pictures/bovenkantschelp.jpg">
  <img src="pictures/bovenkantschelp.jpg" width="650" alt="Shell cameo detail">
</a>

## Effect of HDR and stacking

### Pronounced effect

HDR and stacking can greatly improve photographs. An example is the native copper shown below. A stacked version is shown alongside a single photograph.

<a href="pictures/kopergedegen-stack-5hdr.jpg">
  <img src="pictures/kopergedegen-stack-5hdr.jpg" width="650" alt="Native copper, stacked HDR">
</a>

*The stacked HDR version*

<a href="pictures/kopergedegen-std.jpg">
  <img src="pictures/kopergedegen-std.jpg" width="650" alt="Native copper, single photograph">
</a>

*A single photograph focused on the middle.*

## Subtle effect

The effect can be subtle, but the stacked HDR version shows more detail and sharpness than the single photograph. This is particularly noticeable in the front twig, the detail in the hinge, and the soldering. It makes the difference between an OK-ish image and one that shows everything clearly in a single view. The photograph shows a detail of a brooch with four kinds of joints: gold solder, lead-tin solder, glue and a riveted joint.

<a href="pictures/takje-lood-goud.jpg">
  <img src="pictures/takje-lood-goud.jpg" width="650" alt="Brooch detail">
</a>

*The stacked HDR version*

<a href="pictures/takje-lood-goud-geenstack-geenHDR.jpg">
  <img src="pictures/takje-lood-goud-geenstack-geenHDR.jpg" width="650" alt="Brooch detail">
</a>

*A single photograph focused on the middle.*
