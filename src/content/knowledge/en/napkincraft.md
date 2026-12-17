---
title: "From a rough sketch to a 3D model with Napkincraft"
description: "Draw three boxes, answer a question about size, then add two cups for tiny screws. See how to measure the result and export a STEP file in 54 seconds."
category: "Tutorials"
format: "Video"
date: 2026-12-16
order: 0
version: "v0.1.0"
videoSrc: "/tools/napkincraft/Napkincraft-demo.mp4"
---

Using a phone or tablet? [Try the Android follow-up with a glue-up square](/knowledge/napkincraft-mobile/). The video was recorded with the first desktop preview.

[Download Napkincraft for Windows, macOS or Linux](https://github.com/tyoung515-svg/napkincraft/releases/tag/v0.1.9) · [Open the finished tray in CAD](https://github.com/tyoung515-svg/napkincraft/releases/download/v0.1.9/Workbench-tray.step)

The smallest screws on the bench keep getting lost among the washers. You can draw the tray you want in ten seconds. Turning that drawing into a printable part is where you might get stuck.

Napkincraft lets you explain the part in your own words and point to what you want to change. Your AI helps translate those decisions into CAD instructions. SolidCraft builds the geometry.

## Start with the space you have

Draw a big rectangle, split off two smaller compartments and type “A tray for screws, nuts and washers. Round the corners.”

The useful first reply is a question. **How much bench space can the tray take up?** In the video we choose 180 × 112 mm. The first model has three sections and stands 28 mm tall.

## Point to the change

Choose **Top**, then **Mark up**. Circle two spots in the big compartment and type “Add two cups here for tiny screws. Make the tray teal.”

![Two red circles mark the spots for the cups on a top view of the first tray.](/tools/napkincraft/03-markup.png)

The circles say where. The word *cups* tells the agent that the screws need a bottom to sit on. Rotate the new model and check inside both cups. If you want to compare it with the original, select **V1**.

## Check a dimension yourself

On the revised model, choose **Measure**, select **Edge** and click the circular rim. Napkincraft reads the diameter from the model. In this example the opening measures **32 mm**. You can now export a STEP file for further CAD work.

![The selected rim on the teal tray measures 32 mm across.](/tools/napkincraft/05-measure.png)

The goal is to make it easier to get an idea out of your head. You still decide what fits, how thick the walls should be and whether the material and manufacturing process suit the job.

## Try it with your own AI

The desktop preview includes SolidCraft CLI and opens a sketchpad in your browser. **Local** mode lets you try the sample tray without an account. For a conversation, open **AI connections** or [connect an agent through MCP](https://github.com/tyoung515-svg/napkincraft#use-your-agent). Review what you send to your chosen provider, especially when working with private drawings.

The walkthrough uses scripted agent replies so you can reproduce it offline. Napkincraft builds the real part, measures it and exports the STEP file during the recording.

[Browse the MIT-licensed source and screenshots](https://github.com/tyoung515-svg/napkincraft) · [Download the video](https://github.com/tyoung515-svg/napkincraft/releases/download/v0.1.9/Napkincraft-demo.mp4)
