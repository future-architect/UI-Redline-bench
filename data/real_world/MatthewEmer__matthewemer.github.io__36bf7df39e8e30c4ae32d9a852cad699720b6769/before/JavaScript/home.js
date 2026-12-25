var inDarkMode = true;

var colourDependentElementIds = ["colour-scheme", "colour-switch", "home-button", "groundhopping-button", "summary-button", "linkedin-button", "github-button", "colour-switch-mobile", "home-button-mobile", "groundhopping-button-mobile", "summary-button-mobile", "linkedin-button-mobile", "github-button-mobile"];
var colourChangeFiles = {
    "colour-scheme": ["href", "./CSS/colour-scheme", ".css"],
    "colour-switch": ["src", "./Assets/colour-switch", ".png"],
    "home-button": ["src", "./Assets/home", ".png"],
    "groundhopping-button": ["src", "./Assets/groundhopping", ".png"],
    "summary-button": ["src", "./Assets/personal-summary", ".png"],
    "linkedin-button": ["src", "./Assets/linkedin", ".png"],
    "github-button": ["src", "./Assets/github", ".png"],
    "colour-switch-mobile": ["src", "./Assets/short-switch", ".png"],
    "home-button-mobile": ["src", "./Assets/short-home", ".png"],
    "groundhopping-button-mobile": ["src", "./Assets/short-groundhopping", ".png"],
    "summary-button-mobile": ["src", "./Assets/short-summary", ".png"],
    "linkedin-button-mobile": ["src", "./Assets/short-linkedin", ".png"],
    "github-button-mobile": ["src", "./Assets/short-github", ".png"]
};

function ToggleColourMode()
{
    console.log("Toggling Colour Scheme.");
    inDarkMode = !inDarkMode;

    var suffix = "-dark";
    if (!inDarkMode) { suffix = "-light"; }

    for (var i = 0; i < colourDependentElementIds.length; i++)
    {
        var elementName = colourDependentElementIds[i]
        var element = document.getElementById(elementName);
        var elementFiles = colourChangeFiles[elementName];

        element.setAttribute(elementFiles[0], elementFiles[1] + suffix + elementFiles[2]);
    }
}


function GetHighlight(elementIndex)
{
    elementId = colourDependentElementIds[elementIndex];
    console.log(`Adding highlight to ${elementId}.`);

    element = document.getElementById(elementId);

    var elementFiles = colourChangeFiles[elementId];

    var suffix = "-dark";
    if (!inDarkMode) { suffix = "-light"; }

    element.setAttribute(elementFiles[0], elementFiles[1] + suffix + "-hover" + elementFiles[2]);
}


function RemoveHighlight(elementIndex)
{
    elementId = colourDependentElementIds[elementIndex];
    console.log(`Removing highlight from ${elementId}.`);

    element = document.getElementById(elementId);
    var elementFiles = colourChangeFiles[elementId];

    var suffix = "-dark";
    if (!inDarkMode) { suffix = "-light"; }

    element.setAttribute(elementFiles[0], elementFiles[1] + suffix + elementFiles[2]);
}

const closeButton = document.getElementById("closeButton");
const popup = document.getElementById("popup");
const popupBody = document.getElementById("popupBody");
const triggers = document.querySelectorAll(".popup-trigger");

const contentIds = ["education-content", "relevant-experience-content", "other-experience-content", "projects-content", "licences-content"];
var activeContent = null;

triggers.forEach(trigger => {
    trigger.addEventListener("click", () => {
        var content = trigger.getAttribute("content");

        console.log(trigger);

        contentIds.forEach(contentId => {
            console.log(`${contentId}, ${content + "-content"}`);
            if (contentId === content + "-content")
            {
                activeContent = document.getElementById(contentId);

                popup.style.display = "flex";
                activeContent.style.display = "flex";
            }
        });
    })
});

closeButton.onclick = () => {
    activeContent.style.display = "none";
    popup.style.display = "none";
}

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    activeContent.style.display = "none";
    popup.style.display = "none";
  }
});