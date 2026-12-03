/**
 * Manufacturers whose manuals document FTP transfer, linked from the camera
 * setup page. Manuals are per body, so each link opens the brand's manual
 * portal; the hint on where to look lives in `t.guide.brands`.
 */
export const cameraBrands = [
  { id: "sony", name: "Sony", url: "https://www.sony.com/electronics/support" },
  { id: "canon", name: "Canon", url: "https://cam.start.canon/" },
  { id: "nikon", name: "Nikon", url: "https://onlinemanual.nikonimglib.com/" },
  { id: "fujifilm", name: "Fujifilm", url: "https://fujifilm-dsc.com/en/manual/" },
] as const;
