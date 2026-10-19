# Paper figure and source review — 2026-10-18

All8figure families actually opened asPNG. Initial3/4/5/7/8presentation corrections andoldartifacts preserved in correction_notes/2026-10-18_paper_visual_layout.md and.runtime/paper_layout_before_qa. Revised3/4/5/7/8actually reopened; current1/2/6PNGbyte hashes exactly match alreadyinspectedinitialfiles, so their actualinspection remains applicable. No new rendering/visualPASS inferred from mere image existence.

- Figure1: source565/27 -> Dev449/21 ->6candidates/5comparators -> allfits/allpredictions -> historicallyexposedConf116/6; boxes/arrows/labels inside canvas.
- Figure2: complete8algorithm×6level×2targetmain matrix; numbers readable andcommon color scale includesbaseline; perGPU scores restoredtotalW. Different-support caveat explicit.
- Figure3: all6levels, row/equalpoint estimates andexact95%clusterCI, actualruns/models perlevel, L4only2models. Movednoteoutside data; no CI overlap/clipping observed.
- Figure4: all5lockedtransitions forDev/Conf androw/equal; signedB−A values andbounds remainunaltered. Eachpanelnow shows actualD_AB/C_AB runs/models includingConf34/2; zerolines andnegative-improves labels readable.
- Figure5: selectedcandidatealgorithm at eachlevel, bothoriginaltarget representations, GPUcount1/2/4/8 andcommonW yscale; explicitDevelopment/descriptive-composition scope. Not causalGPUscaling; sourceCSV retainsallalgorithms/supports.
- Figure6: all6scatter panels, actual116/116/116/107/107/34runs and6/6/6/5/5/2models, sharedWaxes, identityline; no deletion/zoomconcealing data. Negativepredictions would remain (tested); actualmainnegativecount0.
- Figure7: revised3×2layout, fullmodelbasename IDs readable, allcoveredmodels retained, commonWscale, shorterunitlabel fullyinsidecanvas; no rightedgecropping now.
- Figure8: all6Dev/Conf gaps onWscale; qualification in title; removedtextoverfirstpoint, markers/legendvisible. Differentpopulations/procedures are not same-supportdegradation.

Source_data andtablefamilies verified against canonicalfrozenmetrics/predictions via generatedsource receipt; source receipt unchanged byvisualcorrection. Tables1–7retaincoverage, hierarchy, all128Devrecords, sixConfrows, fivefixedcomparators, all64targetpairs/GPU-countslices andnoautochampiontradeoff. Actualreport has6RQs, explicitconditional/multiplecomparison/history/2modelcaveats; no mathematicalchangesorConfadaptation. Humanreview stillrequired in finalindependentwholebranchreview; corePENDINGuntil14gates/tests/repro/review.
