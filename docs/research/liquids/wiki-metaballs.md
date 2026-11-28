<!--
================================================================
FUENTE: https://en.wikipedia.org/wiki/Metaballs
  (revisión permanente: https://en.wikipedia.org/w/index.php?title=Metaballs&oldid=1384672876)
Recuperado: 2026-11-28. Licencia del texto: CC BY-SA 4.0
(Wikipedia — ver pie del artículo). Material de investigación:
inspiración, no código. Nada de aquí entra a TRAKKART.
Abajo, el contenido ÍNTEGRO tal como se recuperó (conversión
mecánica HTML→markdown del fetcher; ni una palabra reescrita).
================================================================
-->

[Jump to content](#bodyContent)

Main menu

move to sidebar hide

Navigation

- [Main page](/wiki/Main_Page "Visit the main page [z]")

- [Contents](/wiki/Wikipedia:Contents "Guides to browsing Wikipedia")

- [Current events](/wiki/Portal:Current_events "Articles related to current events")

- [Random article](/wiki/Special:Random "Visit a randomly selected article [x]")

- [About Wikipedia](/wiki/Wikipedia:About "Learn about Wikipedia and how it works")

- [Contact us](//en.wikipedia.org/wiki/Wikipedia:Contact_us "How to contact Wikipedia")

Contribute

- [Help](/wiki/Help:Contents "Guidance on how to use and edit Wikipedia")

- [Learn to edit](/wiki/Help:Introduction "Learn how to edit Wikipedia")

- [Community portal](/wiki/Wikipedia:Community_portal "The hub for editors")

- [Recent changes](/wiki/Special:RecentChanges "A list of recent changes to Wikipedia [r]")

- [Upload file](/wiki/Wikipedia:File_upload_wizard "Add images or other media for use on Wikipedia")

- [Special pages](/wiki/Special:SpecialPages "A list of all special pages [q]")

[ ![Wikipedia](/static/images/mobile/copyright/wikipedia-wordmark-en-25.svg) ![The Free Encyclopedia](/static/images/mobile/copyright/wikipedia-tagline-en-25.svg)](/wiki/Main_Page)

[ Search](/wiki/Special:Search "Search Wikipedia [f]")

Search

- [Donate](https://donate.wikimedia.org/?wmf_source=donate&wmf_medium=sidebar&wmf_campaign=en.wikipedia.org&uselang=en)

- [Create account](/w/index.php?title=Special:CreateAccount&returnto=Metaballs "You are encouraged to create an account and log in; however, it is not mandatory")

- [Log in](/w/index.php?title=Special:UserLogin&returnto=Metaballs "You're encouraged to log in; however, it's not mandatory. [o]")

- [ Donate](https://donate.wikimedia.org/?wmf_source=donate&wmf_medium=sidebar&wmf_campaign=en.wikipedia.org&uselang=en)

- [ Create account](/w/index.php?title=Special:CreateAccount&returnto=Metaballs "You are encouraged to create an account and log in; however, it is not mandatory")

- [ Log in](/w/index.php?title=Special:UserLogin&returnto=Metaballs "You're encouraged to log in; however, it's not mandatory. [o]")

## Contents

move to sidebar hide

- [](#)

  (Top)

- [](#Definition)

  1 Definition

- [](#Implementation)

  2 Implementation

- [](#See_also)

  3 See also

- [](#References)

  4 References

- [](#Further_reading)

  5 Further reading

- [](#External_links)

  6 External links

# Metaballs

From Wikipedia, the free encyclopedia

N-dimensional isosurfaces which can meld together

Not to be confused with [Meatballs](https://en.wikipedia.org/wiki/Meatballs "Meatballs").

1: The influence of 2 positive metaballs on each other.
2: The influence of a negative metaball on a positive metaball by creating an indentation in the positive metaball's surface.

In [computer graphics](https://en.wikipedia.org/wiki/Computer_graphics "Computer graphics"), **metaballs**, also known as **blobby objects**, are organic-looking *n*-dimensional [isosurfaces](https://en.wikipedia.org/wiki/Isosurface "Isosurface"), characterised by their ability to meld together when in close proximity to create single, contiguous objects.

In [solid modelling](https://en.wikipedia.org/wiki/Solid_modelling "Solid modelling"), [polygon meshes](https://en.wikipedia.org/wiki/Polygon_mesh "Polygon mesh") are commonly used. In certain instances, however, metaballs are superior. A metaball's "blobby" appearance makes them versatile tools, often used to model organic objects and also to create base meshes for [sculpting](https://en.wikipedia.org/wiki/Digital_sculpting "Digital sculpting").

The technique for [rendering](https://en.wikipedia.org/wiki/Rendering_\(computer_graphics\) "Rendering (computer graphics)") metaballs was invented by [Jim Blinn](https://en.wikipedia.org/wiki/Jim_Blinn "Jim Blinn") in the early 1980s to model atom interactions for [Carl Sagan](https://en.wikipedia.org/wiki/Carl_Sagan "Carl Sagan")'s 1980 TV series *[Cosmos](https://en.wikipedia.org/wiki/Cosmos:_A_Personal_Voyage "Cosmos: A Personal Voyage")*. It is also referred to colloquially as the "[jelly](https://en.wikipedia.org/wiki/Jelly_\(food\) "Jelly (food)") effect" in the [motion](https://en.wikipedia.org/wiki/Motion_graphic_design "Motion graphic design") and [UX design](https://en.wikipedia.org/wiki/User_experience_design "User experience design") community, commonly appearing in [UI](https://en.wikipedia.org/wiki/User_interface "User interface") elements such as navigations and buttons.

## Definition

Each metaball is defined as a [function](https://en.wikipedia.org/wiki/Function_\(mathematics\) "Function (mathematics)") in *n* dimensions (e.g., for three dimensions, f(x,y,z); three-dimensional metaballs tend to be most common, with two-dimensional implementations popular as well). A thresholding value is also chosen, to define a solid volume. Then,

∑imetaballi(x,y,z)≥threshold

that is, all points larger than the threshold are inside the metaball.

## Implementation

A typical function chosen for metaballs is simply inverse distance, that is, the contribution to the thresholding function falls off asymptotically toward zero as the distance from the center of the metaball increases:

: f(r)=ar

where a scales the magnitude of the contribution (changing the radius of a metaball) and r is the distance from the ball's center, calculated from Cartesian coordinates as:

: r=(x−x0)2\+(y−y0)2\+(z−z0)2

where (x0,y0,z0) is the center of the metaball.

Various other falloff functions have historically been used for reasons of computational efficiency. Desirable properties of the function include:

- [Finite support](https://en.wikipedia.org/wiki/Finite_support "Finite support"). A function with finite support goes to zero at a maximum radius. When evaluating the metaball field, any points beyond their maximum radius from the sample point can be ignored. [Nearest neighbor search](https://en.wikipedia.org/wiki/Nearest_neighbor_search "Nearest neighbor search") can ensure only adjacent metaballs need to be evaluated regardless of the total number in the field.

- [Smoothness](https://en.wikipedia.org/wiki/Smoothness "Smoothness"). Because the [isosurface](https://en.wikipedia.org/wiki/Isosurface "Isosurface") is the result of adding the fields together, its smoothness is dependent on the smoothness of the falloff curves.

More complicated models use an [inverse square law](https://en.wikipedia.org/wiki/Inverse_square_law "Inverse square law"), or a [Gaussian](https://en.wikipedia.org/wiki/Gaussian_distribution "Gaussian distribution") potential constrained to a finite radius or a mixture of polynomials to achieve smoothness. The Soft Object model by the Wyvill brothers provides higher degree of smoothness.

A simple generalization of metaballs is to apply the falloff curve to distance-from-lines or distance-from-surfaces.

There are a number of ways to render the metaballs to the screen. In the case of three dimensional metaballs, the two most common are [brute-force raycasting](https://en.wikipedia.org/wiki/Raycasting "Raycasting") and the [marching cubes](https://en.wikipedia.org/wiki/Marching_cubes "Marching cubes") algorithm.

## See also

- [NURBS](https://en.wikipedia.org/wiki/NURBS "NURBS")

- [Bézier surface](https://en.wikipedia.org/wiki/Bézier_surface "Bézier surface")

## References

1. ["blobby model"](https://www.encyclopedia.com/computing/dictionaries-thesauruses-pictures-and-press-releases/blobby-model). *A Dictionary of Computing*. [Oxford University Press](https://en.wikipedia.org/wiki/Oxford_University_Press "Oxford University Press"). 2019. Retrieved 2023-10-27 – via www.encyclopedia.com.

2. Ward, Matthew. ["An Overview of Metaballs/Blobby Objects"](https://web.cs.wpi.edu/~matt/courses/cs563/talks/metaballs.html). [Worcester Polytechnic Institute](https://en.wikipedia.org/wiki/Worcester Polytechnic Institute). Retrieved 2023-10-27.

3. ["Art of Joe Daniels: Digital Sculpting Tutorial"](https://artofjoe.blogspot.com/2007/10/digital-sculpting-tutorial.html). 8 October 2007.

4. ["CG Notes: Metaballs Intro"](http://steve.hollasch.net/cgindex/misc/metaballs.html).

5. ["The "jelly effect" has recently been very popular and used in lots of animations. … | After effect tutorial, Adobe after effects tutorials, Motion graphics tutorial"](https://www.pinterest.com/pin/400679698081921760/). *Pinterest*. Retrieved 2020-08-11.

6. Blinn, James Frederick (1982). ["A generalization of algebraic surface drawing"](https://dl.acm.org/doi/10.1145/357306.357310). *ACM Transactions on Graphics*. **1** (3): 235–256.

7. Wyvill, Geoff; McPheeters, Craig; Wyvill, Brian (1986-08-01). ["Data structure forsoft objects"](https://link.springer.com/article/10.1007/BF01900346). *The Visual Computer*. **2** (4): 227–234.

## Further reading

- Blinn, J. F. (July 1982). ["A Generalization of Algebraic Surface Drawing"](https://dl.acm.org/doi/pdf/10.1145/357306.357310). *[ACM Transactions on Graphics](https://en.wikipedia.org/wiki/ACM_Transactions_on_Graphics "ACM Transactions on Graphics")*. **1** (3): 235–256.

## External links

- [Interactive 2D metaballs](https://www.desmos.com/calculator/hkvv0eydjf) using the online [Desmos](https://en.wikipedia.org/wiki/Desmos "Desmos") graphing calculator

- [Implicit Surfaces article](http://paulbourke.net/geometry/implicitsurf/index.html) by Paul Bourke

- [Meta Objects article](https://docs.blender.org/manual/en/latest/modeling/metas/introduction.html) from [Blender](https://en.wikipedia.org/wiki/Blender_\(software\) "Blender")

- [Metaballs article](https://web.archive.org/web/20141103023010/http://www.siggraph.org/education/materials/HyperGraph/modeling/metaballs/metaballs.htm) from [SIGGRAPH](https://en.wikipedia.org/wiki/SIGGRAPH "SIGGRAPH") website

- "[Exploring Metaballs and Isosurfaces in 2D](https://www.gamedev.net/tutorials/_/technical/graphics-programming-and-theory/exploring-metaballs-and-isosurfaces-in-2d-r2556)", 3 September 2008, Stephen Whitmore, gamedev.net

Retrieved from "[https://en.wikipedia.org/w/index.php?title=Metaballs&oldid=1384672876](https://en.wikipedia.org/w/index.php?title=Metaballs&oldid=1384672876)"

- Text is available under the [Creative Commons Attribution-ShareAlike 4.0 License](https://en.wikipedia.org/wiki/Wikipedia:Text_of_the_Creative_Commons_Attribution-ShareAlike_4.0_International_License); additional terms may apply.
- This page was last edited on 9 November 2026, at 13:55 (UTC).
