// FOODIE HUB - JAVASCRIPT


// Welcome message in browser console

console.log("Welcome to Foodie Hub! 🦚");


// Automatically hide flash messages

document.addEventListener("DOMContentLoaded", function () {

    const messages = document.querySelectorAll(".flash");

    messages.forEach(function (message) {

        setTimeout(function () {

            message.style.transition = "opacity 0.5s";

            message.style.opacity = "0";

            setTimeout(function () {
                message.remove();
            }, 500);

        }, 4000);

    });

});


// Confirm before deleting items

function confirmDelete() {

    return confirm("Are you sure you want to delete this item?");

}