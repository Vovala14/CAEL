# Astra external inputs

Install requirements-astro.txt and set CAEL_ASTRO_DATA to a writable location outside the code directory. Read each module's docstring before acquiring or processing data.

- Use NOIRLab Astro Data Lab's NSC DR2 access instructions and the fetch_nsc module for the supported DES-field catalogue workflow. Review the query and download size first. https://datalab.noirlab.edu/data/nsc
- Obtain nightly alert bundles using the ZTF Alert Archive instructions. The stream_ztf module accepts YYYYMMDD night tags and converts the corresponding archive alerts to local NPZ columns. https://www.ztf.caltech.edu/ztf-alert-stream.html
- Obtain authorized DECam FITS inputs through the NOIRLab Astro Data Archive for the optional cutout and image vetting tools. https://astroarchive.noirlab.edu/
- The optional ITF and MPCORB comparison tools consume local files acquired from the Minor Planet Center. Set paths according to the module documentation. https://minorplanetcenter.net/

Keep source-specific access, attribution and redistribution terms with the data. This ZIP includes an authored synthetic fixture. Its checks do not contact survey services or submit anything to the Minor Planet Center.
