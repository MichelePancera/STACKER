<?php
// Writes maximalocal.mac (STACK's own installer makes it, from config.php) and optimise.mac, which saves Maxima with STACK
// loaded: as STACK's Optimising_Maxima.md and goemaxima do.
//   php maxima_image.php STACK_FOLDER FOLDER_FOR_THEM
[, $stack, $out] = $argv;
chdir("$stack/api/public");
require_once("$stack/api/config.php");
require_once("$stack/api/emulation/MoodleEmulation.php");
require_once("$stack/locallib.php");
require_once("$stack/stack/cas/installhelper.class.php");
file_put_contents("$out/maximalocal.mac", stack_cas_configuration::generate_maximalocal_contents());
file_put_contents("$out/optimise.mac", <<<MAC
load(coma);
load(lsquares);
load("$out/maximalocal.mac");
load("$stack/stack/maxima/stackmaxima.mac");
load(stats);
load(distrib);
load(descriptive);
load(simplex);
:lisp (sb-ext:save-lisp-and-die "$out/maxima-optimised" :toplevel #'run :executable t)

MAC);
