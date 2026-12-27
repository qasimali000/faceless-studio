import React from "react";
import { Composition, registerRoot } from "remotion";
import { Reel } from "./reel.jsx";
import { Scene } from "./scenes.jsx";

const timing = ({ props }) => ({ durationInFrames: props.frames ?? 90, fps: props.fps ?? 30 });

const Root = () => (
  <>
  <Composition
    id="scene"
    component={Scene}
    width={1080}
    height={1920}
    fps={30}
    durationInFrames={90}
    defaultProps={{ board: { style: "statement", heading: "", items: [] }, at: [], theme: 0, variant: 0 }}
    calculateMetadata={timing}
  />
  <Composition id="reel" component={Reel} width={1080} height={1920} fps={30} durationInFrames={90}
    defaultProps={{ shots: [] }} calculateMetadata={timing} />
  </>
);

registerRoot(Root);
