---
title: "Measure and revise a glue-up square with Napkincraft on Android"
description: "Use a drawing to estimate a rail width, check it on the 3D part and try two changes from the same starting point. All on a phone or tablet, offline."
category: "Tutorials"
format: "Write-up"
date: 2026-12-17
order: -1
version: "v0.1.9"
---

The drawing says the rail is **16 mm** wide. We measured it on screen and got **16.3 mm**. Which number would you send to the printer?

In [our first Napkincraft walkthrough](/knowledge/napkincraft/) we drew a tray for loose screws. This time we’re at the bench with a different problem. A glue-up square helps hold two boards at a right angle. We want wider rails for the clamp jaws, but we still need room to get a jaw through the middle.

You can try a wider rail and a lower profile on an Android phone or tablet. The CAD work runs on the device. This whole walkthrough uses **Local** mode, so once you have the app and drawing you can put the phone in airplane mode. You won’t need a PC, account or API key.

[Download the signed Android preview](https://github.com/tyoung515-svg/napkincraft/releases/download/v0.1.9/Napkincraft-0.1.9-Android-preview.apk) · [Save the glue-up square drawing](/tools/napkincraft/Glue-up.png)

Use Android 10 or newer with a recent Android System WebView and WebGL 2. If you’re updating, export your important designs first and install over the existing signed preview. Uninstalling clears local projects.

## Get a number from the picture

Tap **+ New** at the top, or **+** on a small screen. Pick **Choose a photo** and open the drawing. For your own part, use **Take a photo**. Lay a ruler flat beside the feature at the same height and shoot straight down.

1. Tap **Measure photo**. Mark the two ends of the full outside span in blue, from the inside corner of the boards to the far end of the square. Enter **120** in **Reference (mm)**.
2. Tap across the straight section of the left rail. The orange line gives the estimated width.
3. Choose **Full screen** and pinch to zoom. Each point locks when you lift your finger. To adjust one, tap it, choose **Unlock point**, drag it into place and tap **Lock point**.

<div class="phone-comparison">
<figure><a href="/tools/napkincraft/12-photo-ruler.webp"><img src="/tools/napkincraft/12-photo-ruler.webp" width="780" height="1690" alt="A blue line spans the 120 mm outside width of the square. A short orange line crosses the left rail."></a><figcaption>The long blue line sets the scale. Use <strong>Again</strong> to keep it for another measurement.</figcaption></figure>
<figure><a href="/tools/napkincraft/14-locked-points.webp"><img src="/tools/napkincraft/14-locked-points.webp" width="780" height="1690" alt="Full-screen view zoomed in on the two orange endpoints, with an estimate of 16.3 mm."></a><figcaption>Zoom in to see where each point landed. Tap either screenshot to enlarge it.</figcaption></figure>
</div>

Even on a flat drawing, a small shift of a fingertip changes the answer. The 0.3 mm difference here tells us about this one attempt. A tilted camera or a ruler below the surface can introduce much larger errors. Check a real part with a ruler or calipers.

**Use in chat** puts the estimate into a draft. You can label it, draw over the picture and explain which dimension matters before you send it. Measuring alone leaves the model untouched.

## Check the width on the 3D model

Open the project menu at the top left and choose **New glue-up jig**. This opens a separate, ready-made 3D model of the square in the drawing. It measures 120 × 120 × 24 mm.

Switch **Isometric** to **Top**, then tap **Measure** and **Edge**. On the left rail, tap the long outside edge, then the parallel inside edge. The first tap reports length. The second reports the distance between the edges. There’s our **16 mm**. That’s the width in the file you’ll slice. The printed width depends on your printer and material.

Close Measure, type **18 mm rails** and tap **Build**. Repeat the same edge check on V2. The outside size is unchanged, so the extra width has to come out of the opening.

<div class="phone-comparison">
<figure><a href="/tools/napkincraft/jig-measured.webp"><img loading="lazy" src="/tools/napkincraft/jig-measured.webp" width="780" height="1600" alt="V1 in top view with parallel edges on the left rail selected in blue and orange."></a><figcaption><strong>V1</strong> · The original model measures 16 mm between the edges.</figcaption></figure>
<figure><a href="/tools/napkincraft/jig-revised.webp"><img loading="lazy" src="/tools/napkincraft/jig-revised.webp" width="780" height="1600" alt="V2 in top view with an 18 mm measurement between the same two edges."></a><figcaption><strong>V2</strong> · The rail is now 18 mm wide. Check that your clamp jaw still fits.</figcaption></figure>
</div>

## Try a second idea without losing the first

Maybe the clamp would fit better if the square sat lower. Close Measure and tap **Step back** below the model. You’re back at V1. Type **20 mm thick** and tap **Build**.

<div class="phone-comparison">
<figure><a href="/tools/napkincraft/jig-v1.webp"><img loading="lazy" src="/tools/napkincraft/jig-v1.webp" width="780" height="1600" alt="The triangular glue-up square in an angled view with the original dimensions in Design chat."></a><figcaption>The original square stands 24 mm tall. Its diagonal brace leaves space for a clamp.</figcaption></figure>
<figure><a href="/tools/napkincraft/jig-history.webp"><img loading="lazy" src="/tools/napkincraft/jig-history.webp" width="780" height="1600" alt="The version menu shows Version 3 from V1 and Version 2 from V1, with Step back below the model."></a><figcaption>Tap the version number to switch between the wider V2 and the lower V3.</figcaption></figure>
</div>

V3 has the original 16 mm rails and a height of 20 mm. **Step back** from here goes straight to V1. If you want both changes together, select V2 and ask for **20 mm thick** there.

## Bring your own part

- **Start with a file.** Choose **+ New → Open a design** for a single solid in STEP or STL. Napkincraft works on a copy. V1 keeps the imported shape. On a rectangular plate, try **center hole 8 mm** in Local mode on either platform. This drills vertically through the center of the original bounding box. Check the location on irregular parts. An export gets a name like `Plate-copy-v2.stl`.
- **Find the component list.** Tap the project name and choose **Parts & features**. Android works on one solid at a time. On desktop, **Parts** appears for multi-part models. Hide a clamp pad to reach the face behind it. Hidden parts still export.
- **Talk it through.** A new blank project starts with an empty chat. For a conversation with your own AI, connect a provider or use the [Claude or Gemini app handoff](https://github.com/tyoung515-svg/napkincraft/blob/v0.1.9/android/README.md). Use **Ask only** to discuss a change. Review the text and sketch data you share. Attaching a photo is a separate choice on supported connections.

## Take it off the screen

Try the **18 mm rail version** from the screenshots. These files came from the Android app. We opened all three on desktop and used the editable copy to lower the height to 20 mm while keeping the wider rails.

<a href="/tools/napkincraft/Glue-up-V2.json" download>Editable design (JSON)</a> · <a href="/tools/napkincraft/Glue-up-V2.step" download>CAD model (STEP)</a> · <a href="/tools/napkincraft/Glue-up-V2.stl" download>Mesh for slicing (STL)</a>

For your own version, choose **Export → STL** for a slicer or **STEP** for CAD. To keep editing a supported single part on desktop, export **Design · JSON** and open it with **New project → Open a design**. Operations and whole-part color travel with it. Keep the original project for chat, photos, face colors and history.

Before gluing, dry-fit both boards and clamps and check the angle with a trusted square. Napkincraft can translate “18 mm rails” into geometry. You still decide whether the jaw fits, the print is stiff enough and the joint closes square.

Napkincraft is MIT licensed. Thanks to SolidCraft for desktop CAD and to Replicad, OpenCascade.js and Open CASCADE Technology for making local CAD possible on Android. [Credits and third-party licenses](https://github.com/tyoung515-svg/napkincraft/blob/v0.1.9/CREDITS.txt) · [All v0.1.9 downloads](https://github.com/tyoung515-svg/napkincraft/releases/tag/v0.1.9)
