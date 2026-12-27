// The sample compositions, kept apart from the studio's own renderer entry.
import React from "react";
import { Composition, registerRoot } from "remotion";
import { Beat } from "./beat.jsx";
import { Tower } from "./physics.jsx";
import { Terminals } from "./terminal.jsx";

const shared = { width: 1080, height: 1920, fps: 30 };

registerRoot(() => (
  <>
    <Composition id="terminal" component={Terminals} {...shared} durationInFrames={240} />
    <Composition id="physics" component={Tower} {...shared} durationInFrames={180} />
    <Composition id="beat" component={Beat} {...shared} durationInFrames={210} />
  </>
));
