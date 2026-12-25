# Visuals: your brand, built to be read

Use this for every chart, diagram or animated picture you show. Paste `brand.css` into the page's `<style>` and use its classes.

## The look comes from brand.css

`brand.css` in this folder is your product's brand, copied there by `implement init`. Its top comment lists the brand's own rules (corners, font, which colors mean what). Follow them.

- Use only its variables and classes. Never hard-code another color.
- Meaning colors (`ok`, `bad`, `warn`, `info`) only when the color means that.
- Identity colors (`c1` to `c4`) to tell actors apart: models, repos, profiles.
- Every picture works in light and dark.

## Readability rules and the research behind them

1. **Put the message in the title.** Say what the picture shows ("Bug fixes stop when the bug can't be reproduced"), not what it is ("Pipeline diagram"). Titles and labels are what people remember and understand. (Borkin et al., Harvard, *Beyond Memorability*, IEEE VIS 2015)
2. **Label things where they are, not in a legend.** The eye shouldn't have to jump between a key and the shape. (Mayer, *Multimedia Learning*, spatial contiguity and signaling)
3. **Four to five groups at most.** Working memory holds about four chunks. More boxes means split the picture. (Cowan, *Behavioral and Brain Sciences* 2001)
4. **Compare quantities by position or length,** using bars or dots on a shared axis. Avoid pie slices, areas and color shades for numbers. (Cleveland & McGill, *JASA* 1984; Munzner, *Visualization Analysis & Design*, UBC 2014)
5. **Color never carries meaning alone.** Pair it with a word or a mark (✓, ✗, a label). Text contrast is at least 4.5:1. (WCAG 2.2, 1.4.1 and 1.4.3)
6. **Animate only order or flow, slowly, and let it stop.** Animation helps when it shows a sequence or a change. It hurts when it decorates. Keep each step at least 1 second, never loop distracting motion behind text, and honor reduced motion. (Tversky, Morrison & Bétrancourt, Stanford, *Animation: can it facilitate?* 2002)
7. **Cut everything that isn't the message.** No shadows, gradients, 3D or background boxes that carry no information. (Tufte, data-ink; Mayer, coherence)

## Checklist before you render

- [ ] Title states the takeaway in one sentence.
- [ ] 5 or fewer main groups. Every shape has a label on it.
- [ ] Only tokens and classes from `brand.css`, following its rules.
- [ ] Status shown by color and a word or mark.
- [ ] Animation shows a sequence, steps of 1 second or more, off under reduced motion.
- [ ] Preview it in light and dark before showing it.
